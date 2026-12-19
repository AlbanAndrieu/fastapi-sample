"""Contract and privacy tests for the SITE health v2 service."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from nabla import access_control
from nabla.api import health_routes, public_status_light, public_status_relay, site_health_v2
from nabla.api.site_architecture_catalog import (
    SiteArchitectureCatalogV2,
    SiteV2Entity,
    SiteV2Metadata,
)
from nabla.api.site_health_v2 import project_site_health_v2, with_cloud_observations


def _catalog():
    return SiteArchitectureCatalogV2(
        catalogRevision="sha256:" + "a" * 64,
        entities=[
            SiteV2Entity(
                kind="Component",
                entityRef="component:default/garage",
                sourcePath="apps/garage/catalog-info.yaml",
                metadata=SiteV2Metadata(name="garage"),
                spec={},
            ),
            SiteV2Entity(
                kind="Resource",
                entityRef="resource:default/postgres",
                sourcePath="apps/postgres/catalog-info.yaml",
                metadata=SiteV2Metadata(name="postgres"),
                spec={},
            ),
        ],
    )


def test_allowlist_revision_and_no_operational_disclosure():
    sample = {
        "state": "fresh",
        "homelab": {
            "services": [
                {
                    "id": "garage",
                    "effective_state": "warn",
                    "url": "https://private.invalid",
                    "internalHost": "172.17.0.24",
                    "token": "SECRET",
                },
            ],
        },
    }
    wire = project_site_health_v2(_catalog(), sample).model_dump()
    assert wire["schemaVersion"] == 2
    assert wire["model"] == "backstage-health"
    assert wire["catalogRevision"] == "sha256:" + "a" * 64
    assert wire["services"][0] == {
        "entityRef": "component:default/garage",
        "state": "warn",
    }
    assert wire["services"][1]["state"] == "unknown"
    assert not any(s in str(wire) for s in ("SECRET", "172.17.0.24", "https://"))


def test_fail_closed_unknown_on_stale_or_ambiguous_evidence():
    sample = {
        "state": "fresh",
        "homelab": {
            "services": [
                {"id": "garage", "state": "fail"},
                {"id": "garage", "state": "ok"},
            ],
        },
    }
    assert project_site_health_v2(_catalog(), sample).services[0].state == "unknown"
    sample["homelab"]["services"] = [{"id": "garage", "state": "fail"}]
    sample["state"] = "stale"
    assert project_site_health_v2(_catalog(), sample).services[0].state == "unknown"
    sample["state"] = "fresh"
    sample["homelab"]["services"][0]["observation_stale"] = True
    assert project_site_health_v2(_catalog(), sample).services[0].state == "unknown"


def test_stale_snapshot_keeps_rows_until_their_own_probe_expires():
    row = {"id": "garage", "effective_state": "warn", "probe_age_seconds": 20.0, "probe_stale_after_seconds": 120.0}
    sample = {"state": "stale", "age_seconds": 40.0, "homelab": {"services": [row]}}
    # 20 s probe + 40 s snapshot age < 120 s: still evidence, not a blank board.
    assert project_site_health_v2(_catalog(), sample).services[0].state == "warn"
    sample["age_seconds"] = 100.0
    assert project_site_health_v2(_catalog(), sample).services[0].state == "unknown"
    sample["age_seconds"] = 0.0
    # Without its own probe clock a stale row cannot be vouched for.
    sample["homelab"]["services"] = [{"id": "garage", "effective_state": "warn"}]
    assert project_site_health_v2(_catalog(), sample).services[0].state == "unknown"
    assert project_site_health_v2(_catalog(), sample).boardState == "stale"
    sample["state"] = "pending"
    sample["homelab"]["services"] = [row]
    assert project_site_health_v2(_catalog(), sample).services[0].state == "unknown"


def test_only_machine_key_can_fetch_site_health(monkeypatch):
    settings = SimpleNamespace(
        diagnostics_access_key=SecretStr("site-machine-key"),
        admin_access_key=None,
        mcp_ops_key=None,
        ops_route_policy_strict=False,
        homelab_trusted_cidrs="82.66.4.247/32",
        homelab_trusted_proxy_cidrs="",
    )
    monkeypatch.setattr(access_control, "get_settings", lambda: settings)
    monkeypatch.setattr(
        health_routes,
        "fetch_site_health_v2",
        AsyncMock(return_value=project_site_health_v2(_catalog(), {"state": "pending"})),
    )
    app = FastAPI()
    app.middleware("http")(access_control.operations_access_middleware)
    health_routes._register_homelab_catalog_routes(app)
    client = TestClient(app)
    assert client.get("/api/site/health/v2").status_code == 401
    assert client.get("/api/site/health/v2", headers={"X-Diagnostics-Key": "bad"}).status_code == 401
    response = client.get(
        "/api/site/health/v2",
        headers={"X-Diagnostics-Key": "site-machine-key"},
    )
    assert response.status_code == 200
    assert response.json()["boardState"] == "pending"
    assert response.headers["cache-control"] == "no-store, max-age=0"
    trace_id = "a" * 32
    traced = client.get(
        "/api/site/health/v2",
        headers={
            "X-Diagnostics-Key": "site-machine-key",
            "traceparent": f"00-{trace_id}-{'b' * 16}-01",
        },
    )
    assert traced.status_code == 200
    assert traced.headers["x-nabla-trace-id"] == trace_id
    invalid = client.get(
        "/api/site/health/v2",
        headers={"X-Diagnostics-Key": "site-machine-key", "traceparent": "not-a-trace"},
    )
    assert invalid.status_code == 200
    assert "x-nabla-trace-id" not in invalid.headers
    denied = client.get(
        "/api/site/health/v2",
        headers={"traceparent": f"00-{trace_id}-{'b' * 16}-01"},
    )
    assert denied.status_code == 401
    assert "x-nabla-trace-id" not in denied.headers


def test_traced_site_health_v2_structlog_does_not_raise_500(monkeypatch):
    """Regression for 2026-10-26 Cloud 500 caused by brace-style logger args."""
    settings = SimpleNamespace(
        diagnostics_access_key=SecretStr("test-machine-key"),
        admin_access_key=None,
        mcp_ops_key=None,
        ops_route_policy_strict=False,
        homelab_trusted_cidrs="82.66.4.247/32",
        homelab_trusted_proxy_cidrs="",
    )
    monkeypatch.setattr(access_control, "get_settings", lambda: settings)
    monkeypatch.setattr(
        health_routes,
        "fetch_site_health_v2",
        AsyncMock(return_value=project_site_health_v2(_catalog(), {"state": "pending"})),
    )
    log_info = MagicMock(wraps=health_routes.logger.info)
    monkeypatch.setattr(health_routes, "logger", SimpleNamespace(info=log_info))
    app = FastAPI()
    app.middleware("http")(access_control.operations_access_middleware)
    health_routes._register_homelab_catalog_routes(app)

    trace_id = "f" * 32
    response = TestClient(app).get(
        "/api/site/health/v2",
        headers={
            "X-Diagnostics-Key": "test-machine-key",
            "traceparent": f"00-{trace_id}-{'1' * 16}-01",
        },
    )
    assert response.status_code == 200
    assert response.headers["x-nabla-trace-id"] == trace_id
    log_info.assert_called_once_with("site_health_v2", trace_id=trace_id)


def test_duplicate_backstage_names_do_not_share_a_single_health_observation():
    """One board ID cannot prove health for two different entity references."""
    base = _catalog()
    ambiguous = SiteArchitectureCatalogV2(
        catalogRevision=base.catalogRevision,
        entities=[
            *base.entities,
            SiteV2Entity(
                kind="Resource",
                entityRef="resource:default/garage",
                sourcePath="apps/garage/catalog-info.yaml",
                metadata=SiteV2Metadata(name="garage"),
                spec={},
            ),
        ],
    )
    board = {
        "state": "fresh",
        "homelab": {
            "services": [
                {"id": "garage", "state": "ok", "url": "http://172.17.0.24:9090"},
                {"id": "postgres", "state": "warn"},
            ],
        },
    }
    projected = project_site_health_v2(ambiguous, board)
    states = {item.entityRef: item.state for item in projected.services}
    assert states["component:default/garage"] == "unknown"
    assert states["resource:default/garage"] == "unknown"
    assert states["resource:default/postgres"] == "warn"
    assert "172.17.0.24" not in projected.model_dump_json()


def test_scheduled_night_window_state_reaches_the_site():
    sample = {"state": "fresh", "homelab": {"services": [{"id": "garage", "state": "scheduled"}]}}
    assert project_site_health_v2(_catalog(), sample).services[0].state == "scheduled"


def test_row_entity_ref_links_a_renamed_probe_and_is_never_shared():
    """A row whose id differs from the entity name still reaches it via entity_ref."""
    board = {
        "state": "fresh",
        "homelab": {
            "services": [
                # Probe id differs from the Backstage name: matched by its declared ref.
                {"id": "garage-public", "entity_ref": "component:default/garage", "state": "ok"},
                # The same id as the entity name must not also prove that entity.
                {"id": "postgres", "entity_ref": "component:default/garage", "state": "fail"},
            ],
        },
    }
    states = {item.entityRef: item.state for item in project_site_health_v2(_catalog(), board).services}
    # Two rows claim one reference: ambiguous; neither row may prove another ref.
    assert states == {"component:default/garage": "unknown", "resource:default/postgres": "unknown"}

    board["homelab"]["services"] = [{"id": "garage-public", "entity_ref": "component:default/garage", "state": "ok"}, {"id": "garage", "state": "fail"}]
    states = {item.entityRef: item.state for item in project_site_health_v2(_catalog(), board).services}
    # The declared reference wins over a same-named row.
    assert states["component:default/garage"] == "ok"


def test_cloud_join_fails_closed_on_catalog_revision_mismatch():
    """Never reattribute evidence to a different Backstage snapshot."""
    catalog = _catalog()
    previous = project_site_health_v2(catalog, {"state": "pending"})
    updated = catalog.model_copy(update={"catalogRevision": "sha256:" + "b" * 64})
    with pytest.raises(ValueError, match="catalog/health revision mismatch"):
        with_cloud_observations(
            updated,
            previous,
            {"garage": ("ok", 1)},
            {"component:default/garage": "ok"},
            {},
        )


def test_cloud_relay_and_http_are_distinct_revision_bound_evidence():
    catalog = _catalog()
    pending = project_site_health_v2(catalog, {"state": "pending"})
    result = with_cloud_observations(
        catalog,
        pending,
        {"garage": ("scheduled", 30), "postgres": ("fail", 900), "undeclared": ("ok", 1)},
        {"resource:default/postgres": "ok"},
        {"component:default/garage": "fail"},
        {"component:default/garage": 1200, "resource:default/postgres": 15},
    )
    assert result.boardState == "fresh"
    assert [row.state for row in result.services] == ["scheduled", "unknown"]
    evidence = {(row.entityRef, row.source): row for row in result.observations}
    assert evidence[("component:default/garage", "truenas-relay")].ageSeconds == 30
    assert evidence[("resource:default/postgres", "truenas-relay")].freshness == "stale"
    assert evidence[("resource:default/postgres", "public-http")].state == "ok"
    assert evidence[("resource:default/postgres", "public-http")].ageSeconds == 15
    assert "undeclared" not in result.model_dump_json()


def test_cloud_never_overwrites_a_verified_board_row():
    catalog = _catalog()
    board = {
        "state": "stale",
        "age_seconds": 40,
        "homelab": {
            "services": [
                {"id": "garage", "effective_state": "warn", "probe_age_seconds": 20, "probe_stale_after_seconds": 120},
            ],
        },
    }
    projected = project_site_health_v2(catalog, board)
    result = with_cloud_observations(catalog, projected, {"garage": ("ok", 5)}, {}, {})
    assert result.services[0].state == "warn"
    assert result.observations[0].ageSeconds == 60
    assert result.observations[0].freshness == "fresh"


@pytest.mark.asyncio
async def test_cloud_site_health_reads_passive_sources_without_starting_probes(monkeypatch):
    monkeypatch.setenv("TRUENAS_SERVICE_STATUS_RELAY_ENABLED", "true")
    monkeypatch.setenv("FASTAPI_CLOUD_PUBLIC_LIGHT_PROBES_ENABLED", "true")
    catalog = _catalog()
    monkeypatch.setattr(site_health_v2, "fetch_site_catalog_v2", AsyncMock(return_value=catalog))
    source = {
        "catalogRevision": catalog.catalogRevision,
        "entities": [{"entityRef": "resource:default/postgres", "metadata": {"labels": {"albandrieu.com/operational-state": "active"}}}],
    }
    monkeypatch.setattr(site_health_v2, "fetch_catalog_v2_source", AsyncMock(return_value=source))
    monkeypatch.setattr(site_health_v2, "fastapi_cloud_runtime_detected", lambda _host: True)
    monkeypatch.setattr(site_health_v2.health_board, "peek_public_health_board_snapshot", AsyncMock(return_value={"state": "pending"}))
    deep = AsyncMock(side_effect=AssertionError("Cloud V2 must not start private probes"))
    monkeypatch.setattr(site_health_v2.health_board, "get_health_board_snapshot", deep)
    read = AsyncMock(return_value=({"garage": ("ok", 30), "postgres": ("fail", 901)}, 10))
    monkeypatch.setattr(public_status_relay, "read_observations", read)
    monkeypatch.setattr(public_status_light, "hydrate", AsyncMock())
    monkeypatch.setattr(public_status_light, "fresh_public_states", lambda _rev: {"resource:default/postgres": "ok"})
    monkeypatch.setattr(public_status_light, "last_known_public_states", lambda _rev: {})
    monkeypatch.setattr(public_status_light, "public_observation_ages", lambda _rev: {"resource:default/postgres": 3})
    request = Request({"type": "http", "scheme": "https", "server": ("fastapi-sample.fastapicloud.dev", 443), "path": "/api/site/health/v2", "headers": []})
    result = await site_health_v2.fetch_site_health_v2(request)
    assert [entry.state for entry in result.services] == ["ok", "unknown"]
    # ARCH-01 : relais âgé de 901 s > FRESH_SECONDS, la preuve existe mais est périmée.
    assert [entry.reason for entry in result.services] == [None, "stale_evidence"]
    assert len(result.observations) == 3
    read.assert_awaited_once_with(catalog.catalogRevision)
    deep.assert_not_called()


@pytest.mark.parametrize("age", [None, -1, float("nan"), float("inf"), True, "30"])
def test_stale_snapshot_without_finite_clock_cannot_prove_health(age):
    """Regression: a missing/nonfinite board clock must not behave like age=0."""
    board = {
        "state": "stale",
        "age_seconds": age,
        "homelab": {
            "services": [
                {
                    "id": "garage",
                    "state": "ok",
                    "probe_age_seconds": 5,
                    "probe_stale_after_seconds": 120,
                },
            ],
        },
    }
    projected = project_site_health_v2(_catalog(), board)
    assert projected.boardState == "stale"
    assert projected.services[0].state == "unknown"
    assert projected.observations == []


def test_stale_snapshot_age_is_applied_to_observation_clock():
    board = {
        "state": "stale",
        "age_seconds": 7.3,
        "homelab": {
            "services": [
                {
                    "id": "garage",
                    "state": "warn",
                    "probe_age_seconds": 2.2,
                    "probe_stale_after_seconds": 120,
                },
            ],
        },
    }
    projected = project_site_health_v2(_catalog(), board)
    assert projected.services[0].state == "warn"
    assert projected.observations[0].ageSeconds == 10


# --- ARCH-01 : raison fermée d'un UNKNOWN -------------------------------------


def _one(name="garage", spec=None):
    return SiteArchitectureCatalogV2(
        catalogRevision="sha256:" + "a" * 64,
        entities=[
            SiteV2Entity(
                kind="Component",
                entityRef=f"component:default/{name}",
                sourcePath=f"apps/{name}/catalog-info.yaml",
                metadata=SiteV2Metadata(name=name),
                spec=spec or {},
            ),
        ],
    )


def _board(*rows, state="fresh", age=1):
    return {"state": state, "age_seconds": age, "homelab": {"services": list(rows)}}


_REF_GARAGE = "component:default/garage"


@pytest.mark.parametrize(
    ("catalog", "board", "lifecycles", "expected"),
    [
        pytest.param(_one(), _board(), {_REF_GARAGE: "retired"}, "retired", id="retired-label"),
        pytest.param(_one(spec={"lifecycle": "deprecated"}), _board(), {}, "retired", id="retired-spec"),
        pytest.param(_one(), _board({"id": "garage", "state": "unknown", "lifecycle_state": "retired"}), {}, "retired", id="retired-row"),
        pytest.param(_one(), _board(), {_REF_GARAGE: "planned"}, "planned", id="planned-label"),
        pytest.param(_one(), _board({"id": "garage", "state": "unknown", "lifecycle": "disabled", "not_deployed": True}), {}, "disabled", id="disabled-row"),
        pytest.param(_one(), _board({"id": "garage", "state": "unknown", "lifecycle": "job", "not_deployed": True}), {}, "not_deployed", id="not-deployed"),
        pytest.param(_one(), _board({"id": "garage", "state": "ok"}, {"id": "garage", "state": "ok"}), {}, "ambiguous", id="ambiguous-duplicate-id"),
        pytest.param(_one(), _board({"id": "garage", "state": "ok", "observation_stale": True}), {}, "stale_evidence", id="stale-row"),
        pytest.param(_one(), _board({"id": "garage", "state": "ok", "probe_age_seconds": 200, "probe_stale_after_seconds": 120}), {}, "stale_evidence", id="expired-probe"),
        pytest.param(_one(), _board({"id": "other", "state": "ok"}), {}, "not_observed", id="no-row"),
        pytest.param(_one(), _board({"id": "garage", "state": "unknown"}), {}, "no_evidence", id="row-without-verdict"),
        pytest.param(_one(), {"state": "pending"}, {}, "no_evidence", id="pending-board"),
    ],
)
def test_unknown_reason_is_closed_and_explains_each_cause(catalog, board, lifecycles, expected):
    entry = project_site_health_v2(catalog, board, lifecycles).services[0]
    assert entry.state == "unknown"
    assert entry.reason == expected
    assert entry.model_dump() == {"entityRef": _REF_GARAGE, "state": "unknown", "reason": expected}


def test_declared_lifecycle_outranks_runtime_evidence():
    # Doublon ET preuve périmée, mais le catalogue déclare "planned" : le cycle de vie prime.
    board = _board({"id": "garage", "state": "ok", "observation_stale": True}, {"id": "garage", "state": "ok"})
    entry = project_site_health_v2(_one(), board, {_REF_GARAGE: "planned"}).services[0]
    assert (entry.state, entry.reason) == ("unknown", "planned")


def test_lifecycle_label_never_hides_a_verified_state():
    # Un service "planned" qui répond reste ok, sans raison sérialisée.
    entry = project_site_health_v2(_one(), _board({"id": "garage", "state": "ok"}), {_REF_GARAGE: "planned"}).services[0]
    assert entry.state == "ok"
    assert entry.reason is None
    assert entry.model_dump() == {"entityRef": _REF_GARAGE, "state": "ok"}


@pytest.mark.parametrize(
    ("relayed", "lifecycles", "expected"),
    [
        pytest.param({"garage": ("ok", public_status_relay.FRESH_SECONDS + 7450)}, {}, "stale_evidence", id="stale-relay"),
        pytest.param({"other": ("ok", 10)}, {}, "not_observed", id="relay-without-row"),
        pytest.param({"garage": ("inactive", 10)}, {}, "not_deployed", id="relay-inactive"),
        pytest.param({"garage": ("ok", public_status_relay.FRESH_SECONDS + 1)}, {_REF_GARAGE: "disabled"}, "disabled", id="lifecycle-over-stale-relay"),
        pytest.param({}, {}, "no_evidence", id="no-relay"),
    ],
)
def test_cloud_unknown_reason_from_catalog_and_relay(relayed, lifecycles, expected):
    catalog = _one()
    projected = project_site_health_v2(catalog, {"state": "pending"}, lifecycles)
    entry = with_cloud_observations(catalog, projected, relayed, {}, {}).services[0]
    assert (entry.state, entry.reason) == ("unknown", expected)


def test_cloud_fresh_relay_clears_the_reason():
    catalog = _one()
    projected = project_site_health_v2(catalog, {"state": "pending"})
    entry = with_cloud_observations(catalog, projected, {"garage": ("warn", 10)}, {}, {}).services[0]
    assert entry.model_dump() == {"entityRef": _REF_GARAGE, "state": "warn"}


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        pytest.param("unknown", "down", id="outside-enum"),
        pytest.param("unknown", "https://private.invalid", id="url-is-not-a-reason"),
        pytest.param("ok", "planned", id="reason-on-known-state"),
    ],
)
def test_reason_rejects_values_outside_the_contract(state, reason):
    with pytest.raises(ValidationError):
        site_health_v2.SiteHealthServiceV2(entityRef=_REF_GARAGE, state=state, reason=reason)
