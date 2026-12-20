"""Tests for homelab health and internal Backstage v2 route projection."""

import warnings
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nabla.api import catalog_routes, health_board, health_checks, homelab_health
from nabla.config import CORS_ORIGINS
from nabla.routes import register_routes
from tests.unit.catalog_v2_fixture import service as v2_service


@pytest.mark.asyncio
async def test_health_snapshot_only_probes_approved_public_services(monkeypatch) -> None:
    services = [
        v2_service("langfuse", "https://langfuse.albandrieu.com", title="Langfuse", public=True, edge=None),
        v2_service("hello-int", "https://hello.int.albandrieu.com", title="Private", public=False),
    ]
    probe = AsyncMock(
        return_value={
            "id": services[0].service_id,
            "name": "Langfuse",
            "url": "https://langfuse.albandrieu.com/",
            "reachable": True,
            "http_status": 200,
            "state": "ok",
            "tls_trusted": True,
            "latency_ms": 1,
        },
    )
    truenas_probe = AsyncMock(
        return_value={
            "state": "ok",
            "public": {"state": "ok"},
            "internal": None,
            "internal_probe_enabled": False,
        },
    )

    monkeypatch.delenv("HOMELAB_INTERNAL_PROBES_ENABLED", raising=False)
    monkeypatch.setattr(
        homelab_health,
        "fetch_catalog_routes",
        AsyncMock(return_value=services),
    )
    monkeypatch.setattr(homelab_health, "_probe_public_service", probe)
    monkeypatch.setattr(homelab_health, "_probe_truenas", truenas_probe)
    monkeypatch.setattr(homelab_health, "_cached_payload", None)
    monkeypatch.setattr(homelab_health, "_cached_at", 0.0)

    payload = await homelab_health.build_homelab_health_payload()

    assert payload["schema_version"] == 3
    assert payload["truenas"]["state"] == "ok"
    assert len(payload["services"]) == 1
    assert payload["services"][0]["url"] == "https://langfuse.albandrieu.com/"
    assert payload["internal_probes_enabled"] is False
    assert payload["internal_services"] == []
    assert probe.await_count == 1
    assert truenas_probe.await_count == 1


@pytest.mark.asyncio
async def test_internal_probes_cover_private_and_external_services(monkeypatch) -> None:
    services = [
        v2_service("private-service", title="Private service", public=False, backend=("192.168.1.20", 8080)),
        v2_service("service", "https://service.albandrieu.com", title="Exposed service", public=True, edge=None, backend=("192.168.1.21", 3000)),
        v2_service("no-internal-endpoint", title="No internal endpoint", public=False),
    ]
    internal_probe = AsyncMock(
        side_effect=[
            {
                "id": services[0].service_id,
                "name": "Private service",
                "host": "192.168.1.20",
                "port": 8080,
                "reachable": True,
                "state": "ok",
                "latency_ms": 1,
            },
            {
                "id": services[1].service_id,
                "name": "Exposed service",
                "host": "192.168.1.21",
                "port": 3000,
                "reachable": True,
                "state": "ok",
                "latency_ms": 1,
            },
        ],
    )

    monkeypatch.setenv("HOMELAB_INTERNAL_PROBES_ENABLED", "true")
    monkeypatch.setattr(
        homelab_health,
        "fetch_catalog_routes",
        AsyncMock(return_value=services),
    )
    monkeypatch.setattr(homelab_health, "_probe_internal_service", internal_probe)
    monkeypatch.setattr(
        homelab_health,
        "_probe_public_service",
        AsyncMock(
            return_value={
                "id": services[1].service_id,
                "name": "Exposed service",
                "url": "https://service.albandrieu.com/",
                "reachable": True,
                "http_status": 200,
                "state": "ok",
                "tls_trusted": True,
                "latency_ms": 1,
            },
        ),
    )
    monkeypatch.setattr(
        homelab_health,
        "_probe_truenas",
        AsyncMock(
            return_value={
                "state": "ok",
                "public": {"state": "ok"},
                "internal": {"state": "ok"},
                "internal_probe_enabled": True,
            },
        ),
    )
    monkeypatch.setattr(homelab_health, "_cached_payload", None)
    monkeypatch.setattr(homelab_health, "_cached_at", 0.0)

    payload = await homelab_health.build_homelab_health_payload()

    assert payload["internal_probes_enabled"] is True
    assert [row["name"] for row in payload["internal_services"]] == [
        "Private service",
        "Exposed service",
    ]
    assert internal_probe.await_count == 2


@pytest.mark.asyncio
async def test_global_health_rows_always_include_truenas() -> None:
    rows = await health_checks.homelab_healthz_probe_rows()

    assert rows[0][:3] == (
        "albandrieu_truenas",
        "https://truenas.albandrieu.com:7000/",
        "TrueNAS HTTPS",
    )


def test_public_homelab_routes(monkeypatch) -> None:
    health_payload = {
        "schema_version": 3,
        "checked_at": "2026-08-23T00:00:00Z",
        "truenas": {
            "state": "fail",
            "public": {"state": "fail"},
            "internal": None,
            "internal_probe_enabled": False,
        },
        "services": [],
        "internal_probes_enabled": False,
        "internal_services": [],
    }
    catalog = [v2_service("langfuse-web", "https://langfuse.albandrieu.com", title="Langfuse", public=True)]
    health_snapshot = {
        "schema_version": 6,
        "checked_at": health_payload["checked_at"],
        "truenas": health_payload["truenas"],
        "services": [
            {
                "id": "langfuse",
                "name": "Langfuse",
                "url": "https://langfuse.albandrieu.com/",
                "url_derived": False,
                "state": "unknown",
            },
        ],
    }
    monkeypatch.setattr(
        health_board,
        "build_homelab_snapshot",
        AsyncMock(return_value=health_snapshot),
    )
    monkeypatch.setattr(
        homelab_health,
        "build_homelab_health_payload",
        AsyncMock(return_value=health_payload),
    )
    monkeypatch.setattr(
        catalog_routes,
        "fetch_catalog_routes",
        AsyncMock(return_value=catalog),
    )

    app = FastAPI()
    register_routes(app)
    client = TestClient(app)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        health_response = client.get("/api/homelab/health")
        probes_response = client.get("/api/homelab/probes")

    assert health_response.status_code == 200
    health_body = health_response.json()
    assert health_body["schema_version"] == 6
    assert health_body["checked_at"] == health_payload["checked_at"]
    assert health_body["truenas"] == health_payload["truenas"]
    assert len(health_body["services"]) == 1
    service_health = health_body["services"][0]
    assert service_health["id"] == "langfuse"
    assert service_health["name"] == "Langfuse"
    assert service_health["url"] == "https://langfuse.albandrieu.com/"
    assert service_health["url_derived"] is False
    assert service_health["state"] == "unknown"
    assert probes_response.status_code == 200
    assert probes_response.json()["schema_version"] == 3
    assert not any("ORJSONResponse is deprecated" in str(item.message) for item in caught)


def test_cors_origins_include_public_site_and_fastapi_cloud() -> None:
    assert "https://www.albanandrieu.com" in CORS_ORIGINS
    assert "https://fastapi-sample.fastapicloud.dev" in CORS_ORIGINS
    assert all(not origin.endswith("/") for origin in CORS_ORIGINS)


@pytest.mark.asyncio
async def test_public_probes_do_not_inherit_ambient_http_proxy(monkeypatch) -> None:
    """Outside-in probes must retain the actual cloud runtime vantage point."""
    real_client = homelab_health.httpx.AsyncClient
    client_options: list[dict] = []

    def capture_client(**kwargs):
        client_options.append(kwargs)
        return real_client(**kwargs)

    monkeypatch.setenv("HTTPS_PROXY", "http://untrusted-proxy.invalid:8080")
    monkeypatch.delenv("HOMELAB_INTERNAL_PROBES_ENABLED", raising=False)
    monkeypatch.setattr(homelab_health.httpx, "AsyncClient", capture_client)
    monkeypatch.setattr(homelab_health, "fetch_catalog_routes", AsyncMock(return_value=[]))
    monkeypatch.setattr(
        homelab_health,
        "_probe_truenas",
        AsyncMock(return_value={"state": "unknown", "public": None, "internal": None}),
    )
    monkeypatch.setattr(homelab_health, "_cached_payload", None)
    monkeypatch.setattr(homelab_health, "_cached_at", 0.0)

    await homelab_health.build_homelab_health_payload()
    assert any(options.get("trust_env") is False and options.get("follow_redirects") is False for options in client_options)


def test_lan_runtime_never_probes_a_private_int_name_from_outside() -> None:
    # F14 (16/11): hello.int resolved privately on TrueNAS and the public probe said warn.
    hello = v2_service("hello-nginx", "https://hello.int.albandrieu.com", public=True, edge="direct", backend=("172.17.0.24", 8099))
    gatus = v2_service("gatus", "https://gatus.albandrieu.com", public=True)

    lan = homelab_health.public_probe_candidates([hello, gatus], lan_vantage=True)
    cloud = homelab_health.public_probe_candidates([hello, gatus], lan_vantage=False)

    assert [item.service_id for item in lan] == ["gatus"]
    assert [item.service_id for item in cloud] == ["hello-nginx", "gatus"]


def test_lan_runtime_leaves_the_pinned_truenas_host_to_its_dedicated_probe(monkeypatch) -> None:
    # 27/11: truenas.albandrieu.com is pinned to the LAN on TrueNAS; its public probe hit the self-signed UI.
    truenas = v2_service("truenas", "https://truenas.albandrieu.com", public=True, edge="cloudflare")
    gatus = v2_service("gatus", "https://gatus.albandrieu.com", public=True)
    monkeypatch.setattr(homelab_health, "truenas_host_port", lambda: ("truenas.albandrieu.com", 7000))

    assert [item.service_id for item in homelab_health.public_probe_candidates([truenas, gatus], lan_vantage=True)] == ["gatus"]
    assert [item.service_id for item in homelab_health.public_probe_candidates([truenas, gatus], lan_vantage=False)] == ["truenas", "gatus"]

    def invalid():
        raise ValueError("TRUENAS_URL must be an HTTP(S) or WS(S) URL with a host")

    monkeypatch.setattr(homelab_health, "truenas_host_port", invalid)
    assert [item.service_id for item in homelab_health.public_probe_candidates([truenas, gatus], lan_vantage=True)] == ["truenas", "gatus"]


@pytest.fixture(autouse=True)
def _legacy_pfsense_edge(monkeypatch):
    # Ces tests couvrent le chemin pfSense historique ; la Freebox est désormais le défaut.
    monkeypatch.setenv("NETWORK_EDGE_PROVIDER", "pfsense")
