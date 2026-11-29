"""Multi-provider orchestration tests for homelab health."""

import asyncio
from types import SimpleNamespace

import pytest

from nabla.api import homelab_health_evidence as module
from nabla.api import homelab_service_health
from tests.unit.catalog_v2_fixture import service as v2_service
from nabla.api.homelab_runtime import TrueNASRuntimeSnapshot
from nabla.api.homelab_topology import HomelabTopology


@pytest.fixture(autouse=True)
def _no_status_source_reads(monkeypatch) -> None:
    """Catalog status sources query Prometheus; keep these orchestration cases offline."""

    async def unchanged(rows, *, runtime):
        return rows

    monkeypatch.setattr(module, "_append_status_source_evidence", unchanged)


def test_runtime_error_and_cloudflare_uncertainty_are_preserved(monkeypatch) -> None:
    service = v2_service("example", "https://example.albandrieu.com", title="TrueNAS-dependent service", public=True, edge=None)
    runtime = TrueNASRuntimeSnapshot(
        observed_at="2026-09-10T18:00:00Z",
        configured=True,
        reachable=False,
        error="connect timeout",
    )

    async def services():
        return [service]

    async def declared():
        class Catalog:
            services = []

        return Catalog()

    async def runtime_probe():
        return runtime

    async def cloudflare_probe():
        class Cloudflare:
            tunnels = []
            access_applications = []
            stale = True
            configured = True

            def summary(self):
                return {
                    "status_confirmed": False,
                    "warning": "⚠️ Cloudflare global status could not be confirmed",
                }

        return Cloudflare()

    async def topology():
        return HomelabTopology()

    async def dns(**_kwargs):
        return {}

    monkeypatch.setattr(module, "fetch_catalog_routes", services)
    monkeypatch.setattr(module, "fetch_runtime_service_catalog_v2", declared)
    monkeypatch.setattr(module, "fetch_truenas_runtime", runtime_probe)
    monkeypatch.setattr(module, "observe_cloudflare_exposure", cloudflare_probe)
    monkeypatch.setattr(module, "fetch_homelab_topology", topology)
    monkeypatch.setattr(module, "observe_pfsense_dns_posture", dns)

    payload = asyncio.run(module.reconcile_homelab_health_payload({"services": []}))

    assert payload["truenas_runtime_reachable"] is False
    assert payload["truenas_runtime_error"] == "connect timeout"
    assert payload["cloudflare"]["status_confirmed"] is False
    assert payload["reconciliation"]["provider_reads_reused"] is True
    assert payload["reconciliation"]["evidence_priority"] == [
        "truenas_runtime",
        "http_https_tcp",
        "required_dependencies",
        "pfsense",
        "cloudflare",
        "prometheus",
    ]


def test_context_reads_independent_providers_once(monkeypatch) -> None:
    calls = {"declared": 0, "cloudflare": 0, "topology": 0, "pfsense": 0}

    async def declared():
        calls["declared"] += 1
        return object()

    async def cloudflare():
        calls["cloudflare"] += 1
        return object()

    async def topology():
        calls["topology"] += 1
        return object()

    async def pfsense(**_kwargs):
        calls["pfsense"] += 1
        return object()

    monkeypatch.setattr(module, "fetch_runtime_service_catalog_v2", declared)
    monkeypatch.setattr(module, "observe_cloudflare_exposure", cloudflare)
    monkeypatch.setattr(module, "fetch_homelab_topology", topology)
    monkeypatch.setattr(module, "observe_pfsense_dns_posture", pfsense)

    context = asyncio.run(module.prepare_homelab_reconciliation_context([]))

    assert set(context) == {
        "services",
        "declared",
        "cloudflare",
        "topology",
        "pfsense_dns",
        "performance_phases_ms",
    }
    assert set(context["performance_phases_ms"]) == {
        "declared_catalog",
        "cloudflare_exposure",
        "topology",
        "pfsense_posture",
    }
    assert calls == {"declared": 1, "cloudflare": 1, "topology": 1, "pfsense": 1}


def test_reconciliation_reuses_prepared_provider_context(monkeypatch) -> None:
    class Catalog:
        services = []

    class Cloudflare:
        tunnels = []
        access_applications = []
        stale = False
        configured = True

        def summary(self):
            return {
                "configured": True,
                "status_confirmed": True,
                "warning": None,
            }

    async def unexpected_provider_read(*_args, **_kwargs):
        raise AssertionError("prepared provider context must be reused")

    context = {
        "services": [],
        "declared": Catalog(),
        "cloudflare": Cloudflare(),
        "topology": HomelabTopology(),
        "pfsense_dns": {},
        "performance_phases_ms": {
            "declared_catalog": 1.0,
            "cloudflare_exposure": 2.0,
            "topology": 3.0,
            "pfsense_posture": 4.0,
        },
    }
    payload = {
        "checked_at": "2026-09-11T20:00:00Z",
        "services": [],
        "internal_services": [],
        "truenas": {
            "api": {
                "reachable": True,
                "stale": False,
                "last_success_at": "2026-09-11T20:00:00Z",
                "apps": [],
            },
        },
    }

    monkeypatch.setattr(module, "fetch_runtime_service_catalog_v2", unexpected_provider_read)
    monkeypatch.setattr(module, "observe_cloudflare_exposure", unexpected_provider_read)
    monkeypatch.setattr(module, "fetch_homelab_topology", unexpected_provider_read)
    monkeypatch.setattr(module, "observe_pfsense_dns_posture", unexpected_provider_read)
    monkeypatch.setattr(module, "fetch_truenas_runtime", unexpected_provider_read)

    result = asyncio.run(
        module.reconcile_homelab_health_payload(payload, context=context),
    )

    assert result["reconciliation"]["provider_reads_reused"] is True
    assert result["reconciliation"]["truenas_runtime_source"] == "health_api"
    assert result["performance"]["phases_ms"]["truenas_runtime"] >= 0


def test_night_app_off_window_never_fails_its_dependents(monkeypatch) -> None:
    """F13 (16/11): dependents see the night App as scheduled, not as a failure."""
    seen: dict[str, str] = {}

    def propagate(rows, _topology):
        seen.update({row["id"]: row["state"] for row in rows})
        return rows

    rows = [{"id": "bitcoind", "state": "fail", "effective_state": "fail"}, {"id": "mempool", "state": "ok"}]
    night = SimpleNamespace(service_id="bitcoind", schedule="night", lifecycle=None)
    monkeypatch.setattr(homelab_service_health, "in_night_window", lambda _now: False)
    monkeypatch.setattr(module, "build_reconciled_service_health", lambda *_a, **_k: rows)
    monkeypatch.setattr(module, "propagate_required_dependency_health", propagate)
    monkeypatch.setattr(module, "enrich_service_exposure", lambda services, *_a: services)

    class Cloudflare:
        tunnels = []
        access_applications = []
        stale = False
        configured = True

        def summary(self):
            return {"configured": True, "status_confirmed": True, "warning": None}

    context = {
        "services": [night],
        "declared": SimpleNamespace(services=[]),
        "cloudflare": Cloudflare(),
        "topology": HomelabTopology(),
        "pfsense_dns": {},
    }
    payload = {"checked_at": "2026-11-16T14:00:00Z", "services": [], "internal_services": [], "truenas": {"api": {"reachable": True, "stale": False, "apps": []}}}

    result = asyncio.run(module.reconcile_homelab_health_payload(payload, context=context))

    assert seen == {"bitcoind": "scheduled", "mempool": "ok"}
    assert {row["id"]: row["effective_state"] for row in result["services"] if "effective_state" in row} == {"bitcoind": "scheduled"}
