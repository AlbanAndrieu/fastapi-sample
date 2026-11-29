"""Contract and privacy tests for the SITE health v2 service."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from nabla import access_control
from nabla.api import health_routes
from nabla.api.site_architecture_catalog import (
    SiteArchitectureCatalogV2,
    SiteV2Entity,
    SiteV2Metadata,
)
from nabla.api.site_health_v2 import project_site_health_v2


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
    # Two rows claim one reference: ambiguous, so neither ref wins; postgres keeps its own name.
    assert states == {"component:default/garage": "unknown", "resource:default/postgres": "fail"}

    board["homelab"]["services"] = [{"id": "garage-public", "entity_ref": "component:default/garage", "state": "ok"}, {"id": "garage", "state": "fail"}]
    states = {item.entityRef: item.state for item in project_site_health_v2(_catalog(), board).services}
    # The declared reference wins over a same-named row.
    assert states["component:default/garage"] == "ok"
