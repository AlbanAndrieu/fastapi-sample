"""Contract tests for declared/observed homelab reconciliation."""

from __future__ import annotations

import pytest

import nabla.api.homelab_runtime as homelab_runtime
from nabla.api.homelab_declared import RuntimeServiceCatalogV2, RuntimeBinding
from nabla.api.homelab_runtime import (
    TrueNASRuntimeSnapshot,
    _catalog_membership_drift,
    _observed_app,
    build_homelab_status_payload,
    match_runtime_binding,
)
from nabla.api.homelab_topology import HomelabTopology
from tests.unit.catalog_v2_fixture import service as v2_service


async def _no_catalog_membership_drift(_services):
    return {
        "available": True,
        "presentationCount": 0,
        "declaredCount": 0,
        "topologyCount": 0,
        "driftCount": 0,
        "services": [],
    }


def test_runtime_binding_matcher_prefers_explicit_identity() -> None:
    running = _observed_app(
        {
            "id": "openwebui",
            "name": "openwebui",
            "state": "RUNNING",
            "active_workloads": {
                "container_details": [
                    {
                        "service_name": "open-webui",
                        "image": "ghcr.io/open-webui/open-webui:v0.11.0",
                        "state": "running",
                    },
                ],
            },
        },
    )
    stopped = _observed_app(
        {
            "id": "openwebui",
            "name": "openwebui",
            "state": "STOPPED",
            "active_workloads": {},
        },
    )
    exact = RuntimeBinding(
        provider="truenas-app",
        appId="openwebui",
        containerService="open-webui",
    )

    matched, container = match_runtime_binding(running, exact)
    assert matched is True
    assert container is not None
    assert container.service_name == "open-webui"

    matched, container = match_runtime_binding(stopped, exact)
    assert matched is True
    assert container is None

    wrong_identity = RuntimeBinding(
        provider="truenas-app",
        appId="another-app",
        containerService="open-webui",
    )
    assert match_runtime_binding(running, wrong_identity) == (False, None)

    container_only = RuntimeBinding(
        provider="truenas-app",
        containerService="open-webui",
    )
    assert match_runtime_binding(stopped, container_only) == (False, None)


def test_observed_app_preserves_truenas_container_service_name() -> None:
    app = _observed_app(
        {
            "id": "litellm-albandrieu",
            "name": "litellm-albandrieu",
            "state": "RUNNING",
            "active_workloads": {
                "container_details": [
                    {
                        "service_name": "litellm",
                        "image": "ghcr.io/berriai/litellm:main-stable",
                        "state": "running",
                    },
                ],
            },
        },
    )

    assert app.app_id == "litellm-albandrieu"
    assert app.containers[0].service_name == "litellm"


def test_runtime_retries_one_transient_connection_reset(monkeypatch) -> None:
    class ResetOnceAdapter:
        calls = 0

        def list_apps(self):
            self.calls += 1
            if self.calls == 1:
                raise ConnectionResetError(104, "Connection reset by peer")
            return [{"id": "n8n", "state": "RUNNING"}]

    adapter = ResetOnceAdapter()
    monkeypatch.setattr(homelab_runtime, "build_truenas_adapter", lambda: adapter)
    monkeypatch.setattr(homelab_runtime.time, "sleep", lambda _seconds: None)

    snapshot = homelab_runtime.observe_truenas_runtime()

    assert adapter.calls == 2
    assert snapshot.reachable is True
    assert snapshot.apps[0].app_id == "n8n"


def test_runtime_does_not_hide_persistent_connection_reset(monkeypatch) -> None:
    class ResetAdapter:
        calls = 0

        def list_apps(self):
            self.calls += 1
            raise ConnectionResetError(104, "Connection reset by peer")

    adapter = ResetAdapter()
    monkeypatch.setattr(homelab_runtime, "build_truenas_adapter", lambda: adapter)
    monkeypatch.setattr(homelab_runtime.time, "sleep", lambda _seconds: None)

    snapshot = homelab_runtime.observe_truenas_runtime()

    assert adapter.calls == 3
    assert snapshot.reachable is False
    assert "Connection reset by peer" in str(snapshot.error)


def test_runtime_cache_reuses_one_observation(monkeypatch) -> None:
    homelab_runtime._reset_runtime_cache()
    calls = 0
    snapshot = TrueNASRuntimeSnapshot(
        observed_at="2026-08-25T20:00:00Z",
        configured=True,
        reachable=True,
    )

    def fake_observe() -> TrueNASRuntimeSnapshot:
        nonlocal calls
        calls += 1
        return snapshot

    monkeypatch.setattr(homelab_runtime, "observe_truenas_runtime", fake_observe)
    try:
        first = homelab_runtime._cached_truenas_runtime()
        second = homelab_runtime._cached_truenas_runtime()
    finally:
        homelab_runtime._reset_runtime_cache()

    assert first is second
    assert calls == 1


def test_runtime_cache_serves_last_known_good_after_refresh_failure(
    monkeypatch,
) -> None:
    homelab_runtime._reset_runtime_cache()
    good = TrueNASRuntimeSnapshot(
        observed_at="2026-08-25T20:00:00Z",
        configured=True,
        reachable=True,
        apps=[_observed_app({"id": "openwebui", "state": "RUNNING"})],
    )
    failed = TrueNASRuntimeSnapshot(
        observed_at="2026-08-25T20:01:00Z",
        configured=True,
        reachable=False,
        error="temporary websocket failure",
    )
    snapshots = iter([good, failed])
    monkeypatch.setattr(
        homelab_runtime,
        "observe_truenas_runtime",
        lambda: next(snapshots),
    )

    try:
        first = homelab_runtime._cached_truenas_runtime()
        monkeypatch.setattr(homelab_runtime, "_RUNTIME_CACHE_EXPIRES_AT", 0.0)
        second = homelab_runtime._cached_truenas_runtime()
    finally:
        homelab_runtime._reset_runtime_cache()

    assert first.reachable is True
    assert second.reachable is True
    assert second.stale is True
    assert second.apps[0].app_id == "openwebui"
    assert second.error == "temporary websocket failure"


@pytest.mark.asyncio
async def test_status_matches_declared_service_by_container_service(
    monkeypatch,
) -> None:
    catalog = RuntimeServiceCatalogV2.model_validate(
        {
            "schemaVersion": 2,
            "catalogRevision": "sha256:" + "a" * 64,
            "services": [
                {
                    "id": "litellm",
                    "name": "LiteLLM",
                    "kind": "gateway",
                    "category": "ai",
                    "criticality": "high",
                    "sourcePath": "apps/litellm/compose.yml",
                    "composeService": "litellm",
                    "runtime": {
                        "provider": "truenas-app",
                        "containerService": "litellm",
                    },
                },
            ],
        },
    )
    runtime = TrueNASRuntimeSnapshot(
        observed_at="2026-08-24T16:00:00Z",
        configured=True,
        reachable=True,
        apps=[
            _observed_app(
                {
                    "id": "litellm-albandrieu",
                    "name": "litellm-albandrieu",
                    "state": "RUNNING",
                    "active_workloads": {
                        "container_details": [
                            {
                                "service_name": "litellm",
                                "state": "running",
                            },
                        ],
                    },
                },
            ),
        ],
    )

    async def fake_catalog():
        return catalog

    async def fake_runtime():
        return runtime

    monkeypatch.setattr(
        "nabla.api.homelab_runtime.fetch_runtime_service_catalog_v2",
        fake_catalog,
    )
    monkeypatch.setattr("nabla.api.homelab_runtime.fetch_truenas_runtime", fake_runtime)
    monkeypatch.setattr(
        "nabla.api.homelab_runtime._catalog_membership_drift",
        _no_catalog_membership_drift,
    )

    payload = await build_homelab_status_payload()

    assert payload["services"][0]["reconciliation"] == "in_sync"
    assert payload["services"][0]["operationalCriticality"] == "high"
    assert "businessCriticality" not in payload["services"][0]
    assert payload["services"][0]["conditions"] == [
        {
            "type": "Reconciled",
            "status": "True",
            "reason": "InSync",
            "message": ("Declared runtime identity matches one observed provider resource."),
        },
        {
            "type": "Running",
            "status": "True",
            "reason": "Running",
            "message": "TrueNAS App and bound container are running.",
        },
    ]
    assert payload["services"][0]["observed"]["appId"] == "litellm-albandrieu"
    assert payload["observedOnly"] == []
    assert payload["driftSummary"] == {
        "unmappedNotRunning": 0,
        "notRunning": 0,
        "notRunningServices": [],
        "inSync": 1,
        "declaredOnly": 0,
        "bindingConflicts": 0,
        "runtimeUnknown": 0,
        "notObserved": 0,
        "onDemand": 0,
        "observedOnly": 0,
        "hasDrift": False,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("app_state", "stale", "expected_status", "unmapped_not_running"),
    [
        ("RUNNING", False, "True", 0),
        ("STOPPED", False, "False", 1),
        ("STOPPED", True, "Unknown", 0),
        ("DEPLOYING", False, "Unknown", 0),
    ],
)
async def test_status_reports_unmanaged_truenas_apps(
    monkeypatch,
    app_state,
    stale,
    expected_status,
    unmapped_not_running,
) -> None:
    catalog = RuntimeServiceCatalogV2.model_validate(
        {
            "schemaVersion": 2,
            "catalogRevision": "sha256:" + "a" * 64,
            "services": [],
        },
    )
    runtime = TrueNASRuntimeSnapshot(
        observed_at="2026-08-24T16:00:00Z",
        configured=True,
        reachable=True,
        stale=stale,
        apps=[_observed_app({"id": "legacy-app", "state": app_state})],
    )

    async def fake_catalog():
        return catalog

    async def fake_runtime():
        return runtime

    monkeypatch.setattr(
        "nabla.api.homelab_runtime.fetch_runtime_service_catalog_v2",
        fake_catalog,
    )
    monkeypatch.setattr("nabla.api.homelab_runtime.fetch_truenas_runtime", fake_runtime)
    monkeypatch.setattr(
        "nabla.api.homelab_runtime._catalog_membership_drift",
        _no_catalog_membership_drift,
    )

    payload = await build_homelab_status_payload()

    assert payload["observedOnly"][0]["reconciliation"] == "observed_only"
    assert payload["observedOnly"][0]["conditions"][0] == {
        "type": "Reconciled",
        "status": "False",
        "reason": "ObservedOnly",
        "message": "Observed provider resource has no declared catalog identity.",
    }
    assert payload["observedOnly"][0]["observed"]["appId"] == "legacy-app"
    assert payload["observedOnly"][0]["conditions"][1]["type"] == "Running"
    assert payload["observedOnly"][0]["conditions"][1]["status"] == expected_status
    assert payload["driftSummary"]["unmappedNotRunning"] == unmapped_not_running
    # An unmatched App is not a proven outage of a declared service.
    assert payload["driftSummary"]["notRunning"] == 0
    assert payload["driftSummary"]["observedOnly"] == 1
    assert payload["driftSummary"]["hasDrift"] is True


@pytest.mark.asyncio
async def test_status_matches_stopped_app_by_exact_app_id_without_workloads(
    monkeypatch,
) -> None:
    catalog = RuntimeServiceCatalogV2.model_validate(
        {
            "schemaVersion": 2,
            "catalogRevision": "sha256:" + "a" * 64,
            "services": [
                {
                    "id": "openwebui",
                    "name": "Open WebUI",
                    "kind": "ui",
                    "category": "ai",
                    "sourcePath": "apps/openwebui/compose.yml",
                    "composeService": "open-webui",
                    "runtime": {
                        "provider": "truenas-app",
                        "appId": "openwebui",
                        "containerService": "open-webui",
                    },
                },
            ],
        },
    )
    runtime = TrueNASRuntimeSnapshot(
        observed_at="2026-09-08T01:00:00Z",
        configured=True,
        reachable=True,
        apps=[
            _observed_app(
                {
                    "id": "openwebui",
                    "name": "openwebui",
                    "state": "STOPPED",
                    "active_workloads": {},
                },
            ),
        ],
    )

    async def fake_catalog():
        return catalog

    async def fake_runtime():
        return runtime

    monkeypatch.setattr(
        "nabla.api.homelab_runtime.fetch_runtime_service_catalog_v2",
        fake_catalog,
    )
    monkeypatch.setattr("nabla.api.homelab_runtime.fetch_truenas_runtime", fake_runtime)
    monkeypatch.setattr(
        "nabla.api.homelab_runtime._catalog_membership_drift",
        _no_catalog_membership_drift,
    )

    payload = await build_homelab_status_payload()

    assert payload["services"][0]["reconciliation"] == "in_sync"
    assert "operationalCriticality" not in payload["services"][0]
    assert payload["services"][0]["observed"]["appId"] == "openwebui"
    assert payload["services"][0]["observed"]["appState"] == "STOPPED"
    assert "container" not in payload["services"][0]["observed"]
    assert payload["observedOnly"] == []
    # Réconcilié mais arrêté : la sonde doit le signaler, pas le masquer.
    running = [c for c in payload["services"][0]["conditions"] if c["type"] == "Running"]
    assert running == [
        {"type": "Running", "status": "False", "reason": "AppNotRunning", "message": "TrueNAS App state is STOPPED."},
    ]
    assert payload["driftSummary"]["notRunning"] == 1
    assert payload["driftSummary"]["notRunningServices"] == ["openwebui"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("app_state", "container_state", "profiles", "stale", "expected_status", "reason", "not_running"),
    [
        ("RUNNING", None, None, False, "Unknown", "ContainerUnobserved", 0),
        ("RUNNING", "", None, False, "Unknown", "ContainerStateUnknown", 0),
        ("RUNNING", "exited", None, False, "False", "ContainerNotRunning", 1),
        ("RUNNING", "running", None, True, "Unknown", "StaleObservation", 0),
        ("RUNNING", "running", None, False, "True", "Running", 0),
        ("STOPPED", None, ["security"], False, "False", "ComposeProfileStopped", 0),
        ("DEPLOYING", None, ["security"], False, "Unknown", "Deploying", 0),
        ("UNKNOWN", None, ["security"], False, "Unknown", "StateUnknown", 0),
        ("RUNNING", "exited", ["security"], False, "False", "ContainerNotRunning", 1),
    ],
)
async def test_running_condition_requires_fresh_runtime_evidence(
    monkeypatch,
    app_state,
    container_state,
    profiles,
    stale,
    expected_status,
    reason,
    not_running,
) -> None:
    service = {
        "id": "litellm",
        "name": "LiteLLM",
        "kind": "gateway",
        "category": "ai",
        "sourcePath": "apps/litellm/compose.yml",
        "runtime": {
            "provider": "truenas-app",
            "appId": "litellm-albandrieu",
            "containerService": "litellm",
        },
    }
    if profiles is not None:
        service["composeProfiles"] = profiles
    catalog = RuntimeServiceCatalogV2.model_validate(
        {"schemaVersion": 2, "catalogRevision": "sha256:" + "a" * 64, "services": [service]},
    )
    workloads = {"container_details": [{"service_name": "litellm", "state": container_state}]} if container_state is not None else {}
    runtime = TrueNASRuntimeSnapshot(
        observed_at="2026-12-15T20:00:00Z",
        configured=True,
        reachable=True,
        stale=stale,
        apps=[
            _observed_app(
                {
                    "id": "litellm-albandrieu",
                    "state": app_state,
                    "active_workloads": workloads,
                },
            ),
        ],
    )

    async def fake_catalog():
        return catalog

    async def fake_runtime():
        return runtime

    monkeypatch.setattr(homelab_runtime, "fetch_runtime_service_catalog_v2", fake_catalog)
    monkeypatch.setattr(homelab_runtime, "fetch_truenas_runtime", fake_runtime)
    monkeypatch.setattr(
        homelab_runtime,
        "_catalog_membership_drift",
        _no_catalog_membership_drift,
    )

    payload = await build_homelab_status_payload()
    row = payload["services"][0]
    assert row["reconciliation"] == "in_sync"
    assert row["conditions"][0]["status"] == "True"
    running = [condition for condition in row["conditions"] if condition["type"] == "Running"]
    assert len(running) == 1
    assert running[0]["status"] == expected_status
    assert running[0]["reason"] == reason
    assert payload["driftSummary"]["notRunning"] == not_running
    assert payload["driftSummary"]["notRunningServices"] == (["litellm"] if not_running else [])
    assert payload["driftSummary"]["hasDrift"] is False


def test_running_condition_without_container_binding_uses_app_state_only() -> None:
    app = _observed_app({"id": "app-without-container-service", "state": "RUNNING"})
    condition = homelab_runtime._running_condition(
        app,
        None,
        on_demand=False,
        requires_container=False,
        stale=False,
    )
    assert condition["status"] == "True"
    assert condition["message"] == "TrueNAS App is running; no container binding required."


@pytest.mark.asyncio
async def test_catalog_membership_drift_flags_uptime_kuma_contract_split(
    monkeypatch,
) -> None:
    presentation = [
        v2_service(
            "uptime-kuma",
            "https://uptime-kuma.albandrieu.com",
            title="Uptime Kuma",
            backend=("172.17.0.24", 31050),
        ),
    ]
    topology = HomelabTopology.model_validate(
        {
            "version": 1,
            "nodes": [
                {
                    "id": "uptime-kuma",
                    "name": "Uptime Kuma",
                    "kind": "uptime-monitor",
                    "category": "observability",
                },
            ],
            "relations": [],
        },
    )

    async def fake_presentation():
        return presentation

    async def fake_topology():
        return topology

    monkeypatch.setattr(
        homelab_runtime,
        "fetch_catalog_routes",
        fake_presentation,
    )
    monkeypatch.setattr(
        homelab_runtime,
        "fetch_homelab_topology",
        fake_topology,
    )

    drift = await _catalog_membership_drift([])

    assert drift["available"] is True
    assert drift["presentationCount"] == 1
    assert drift["declaredCount"] == 0
    assert drift["topologyCount"] == 1
    assert drift["driftCount"] == 1
    assert drift["services"] == [
        {
            "id": "uptime-kuma",
            "name": "Uptime Kuma",
            "presentation": True,
            "declared": False,
            "topology": True,
        },
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("profiles", "observed", "state", "has_drift"),
    [
        (["security"], False, "on_demand", False),
        (["security"], True, "in_sync", False),
        (None, False, "declared_only", True),
    ],
)
async def test_compose_profile_turns_an_unobserved_service_into_on_demand(
    monkeypatch,
    profiles,
    observed,
    state,
    has_drift,
) -> None:
    service = {
        "id": "opensearch-security",
        "name": "OpenSearch security",
        "kind": "service",
        "category": "security",
        "sourcePath": "apps/opensearch/compose.yml",
        "runtime": {"provider": "truenas-app", "appId": "opensearch", "containerService": "opensearch-security"},
    }
    if profiles is not None:
        service["composeProfiles"] = profiles
    catalog = RuntimeServiceCatalogV2.model_validate(
        {"schemaVersion": 2, "catalogRevision": "sha256:" + "a" * 64, "services": [service]},
    )
    workloads = {"container_details": [{"service_name": "opensearch-security", "state": "running"}]} if observed else {}
    runtime = TrueNASRuntimeSnapshot(
        observed_at="2026-11-21T02:00:00Z",
        configured=True,
        reachable=True,
        apps=[_observed_app({"id": "opensearch", "state": "RUNNING", "active_workloads": workloads})] if observed else [],
    )

    async def fake_catalog():
        return catalog

    async def fake_runtime():
        return runtime

    monkeypatch.setattr("nabla.api.homelab_runtime.fetch_runtime_service_catalog_v2", fake_catalog)
    monkeypatch.setattr("nabla.api.homelab_runtime.fetch_truenas_runtime", fake_runtime)
    monkeypatch.setattr("nabla.api.homelab_runtime._catalog_membership_drift", _no_catalog_membership_drift)

    payload = await build_homelab_status_payload()

    assert payload["services"][0]["reconciliation"] == state
    summary = payload["driftSummary"]
    assert summary["hasDrift"] is has_drift
    assert summary["onDemand"] == (state == "on_demand")
    assert summary["declaredOnly"] == (state == "declared_only")
    if state == "on_demand":
        assert payload["services"][0]["conditions"][0]["reason"] == "ComposeProfile"
