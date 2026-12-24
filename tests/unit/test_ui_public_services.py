"""Temporary public overview must never leak owner-only diagnostic evidence."""

import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from nabla import access_control
from nabla.api import health_board, health_routes, site_architecture_catalog, ui_public_services
from nabla.api.site_health_v2 import verified_health_by_service_id
from nabla.api.site_architecture_catalog import (
    project_site_catalog_v2,
    SiteArchitectureCatalogV2,
    SiteCatalogV2Unavailable,
    SiteV2Entity,
    SiteV2Metadata,
)
from nabla.api.ui_public_services import (
    project_public_ui_services,
    public_ui_services_enabled,
)
from tests.unit.catalog_v2_fixture import catalog as v2_catalog
from tests.unit.catalog_v2_fixture import entity


def _catalog():
    return SiteArchitectureCatalogV2(
        catalogRevision="sha256:" + "a" * 64,
        entities=[
            SiteV2Entity(
                kind="Component",
                entityRef="component:default/garage",
                sourcePath="apps/garage/catalog-info.yaml",
                metadata=SiteV2Metadata(name="garage", title="Garage", tags=["storage", "nist-protect"]),
                spec={"type": "service"},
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


def test_public_overview_strictly_excludes_probe_and_network_fields():
    board = {
        "state": "fresh",
        "homelab": {
            "services": [
                {
                    "id": "garage",
                    "effective_state": "warn",
                    "internalHost": "172.17.0.24",
                    "url": "https://private.invalid:8443",
                    "secret": "NEVER-ECHO",
                },
            ],
        },
    }
    payload = project_public_ui_services(_catalog(), board).model_dump()
    assert payload["model"] == "public-service-overview"
    assert payload["services"] == [
        {
            "name": "Garage",
            "kind": "Component",
            "state": "warn",
            "serviceType": "service",
            "tags": ["storage", "nist-protect"],
        },
        {
            "name": "postgres",
            "kind": "Resource",
            "state": "unknown",
            "serviceType": None,
            "tags": [],
        },
    ]
    assert payload["catalogSource"] == "backstage-v2"
    assert set(payload) == {
        "catalogSource",
        "schemaVersion",
        "model",
        "catalogRevision",
        "boardState",
        "services",
        # Compteur et âge du relais (H05) : aucune adresse, sonde ni identité.
        "relayRows",
        "relayAgeSeconds",
    }
    assert (payload["relayRows"], payload["relayAgeSeconds"]) == (None, None)
    assert not any(sensitive in str(payload) for sensitive in ("172.17.0.24", "private.invalid", "8443", "NEVER-ECHO", "entityRef"))


def test_public_overview_preserves_scheduled_without_marking_outage():
    board = {
        "state": "fresh",
        "homelab": {
            "services": [{"id": "garage", "effective_state": "scheduled"}],
        },
    }
    payload = project_public_ui_services(_catalog(), board)
    assert payload.services[0].state == "scheduled"
    assert payload.services[1].state == "unknown"


def test_unverified_states_stay_unknown():
    board = {
        "state": "stale",
        "homelab": {
            "services": [{"id": "garage", "effective_state": "fail"}],
        },
    }
    assert project_public_ui_services(_catalog(), board).services[0].state == "unknown"


def test_temporary_switch_disables_only_public_projection(monkeypatch):
    monkeypatch.delenv("HOMELAB_UI_PUBLIC_READONLY_ENABLED", raising=False)
    monkeypatch.setenv("HOMELAB_UI_PUBLIC_SERVICES_ENABLED", "false")
    # Old environment config must not silently suppress the temporary fix.
    assert public_ui_services_enabled()
    monkeypatch.setenv("HOMELAB_UI_PUBLIC_READONLY_ENABLED", "false")
    assert not public_ui_services_enabled()


def test_anonymous_public_overview_never_opens_raw_diagnostics(monkeypatch):
    monkeypatch.setenv("HOMELAB_UI_PUBLIC_READONLY_ENABLED", "true")

    async def fake_overview(_request):
        return project_public_ui_services(_catalog(), {"state": "pending"})

    monkeypatch.setattr(
        health_routes,
        "get_public_ui_services",
        AsyncMock(side_effect=fake_overview),
    )
    monkeypatch.setattr(
        access_control,
        "get_settings",
        lambda: SimpleNamespace(
            diagnostics_access_key=None,
            admin_access_key=None,
            mcp_ops_key=None,
            ops_route_policy_strict=True,
            homelab_trusted_cidrs="",
        ),
    )
    app = FastAPI()
    app.middleware("http")(access_control.operations_access_middleware)
    health_routes._register_homelab_catalog_routes(app)

    @app.get("/api/health-board")
    async def private():
        return {"internalHost": "172.17.0.24"}

    client = TestClient(app)
    response = client.get("/api/ui/services")
    assert response.status_code == 200
    assert response.json()["services"][0]["state"] == "unknown"
    assert "internalHost" not in response.text
    assert client.get("/api/health-board").status_code != 200

    monkeypatch.setenv("HOMELAB_UI_PUBLIC_READONLY_ENABLED", "false")
    assert client.get("/api/ui/services").status_code == 404
    assert client.get("/api/health-board").status_code != 200


async def _broken_health_board(_request):
    raise RuntimeError("Private upstream unavailable at 172.17.0.24:9999")


@pytest.mark.asyncio
async def test_directory_survives_failed_diagnostics_with_unknown(monkeypatch):
    monkeypatch.setattr(
        ui_public_services,
        "fetch_site_catalog_v2",
        AsyncMock(return_value=_catalog()),
    )
    monkeypatch.setattr(
        "nabla.api.health_board.get_health_board_snapshot",
        _broken_health_board,
    )

    result = await ui_public_services.get_public_ui_services(None)
    assert result.boardState == "pending"
    assert all(row.state == "unknown" for row in result.services)
    assert "172.17.0.24" not in str(result.model_dump())


@pytest.mark.asyncio
async def test_public_directory_survives_backstage_outage_with_real_snapshot_states(monkeypatch):
    snapshot = v2_catalog(
        entity("garage", title="Garage"),
        entity("gatus", title="Gatus"),
        entity("vaultwarden", title="Vaultwarden"),
    )
    remote = AsyncMock(side_effect=SiteCatalogV2Unavailable("Backstage offline"))
    monkeypatch.setattr(ui_public_services, "fetch_site_catalog_v2", remote)
    monkeypatch.setattr(ui_public_services, "load_projected_snapshot", lambda: project_site_catalog_v2(snapshot))
    monkeypatch.setitem(ui_public_services._backstage_backoff, "retry_after", 0.0)
    monkeypatch.setattr(
        "nabla.api.health_board.get_health_board_snapshot",
        AsyncMock(
            return_value={
                "state": "fresh",
                "homelab": {
                    "services": [
                        {"id": "garage", "effective_state": "warn", "secret": "NEVER-ECHO"},
                        {"id": "gatus", "effective_state": "ok", "internalHost": "172.17.0.24"},
                        {"id": "vaultwarden", "effective_state": "fail", "probe_stale": True},
                    ],
                },
            },
        ),
    )
    result = await ui_public_services.get_public_ui_services(None)
    assert result.catalogSource == "bootstrap-snapshot"
    assert result.boardState == "fresh"
    assert {item.name: item.state for item in result.services} == {
        "Garage": "warn",
        "Gatus": "ok",
        "Vaultwarden": "unknown",
    }
    assert not any(v in result.model_dump_json() for v in ("172.17.0.24", "NEVER-ECHO"))
    assert result.catalogRevision == snapshot["catalogRevision"]

    # No repeated failing Backstage fetch on the anonymous refresh loop.
    again = await ui_public_services.get_public_ui_services(None)
    assert again.model_dump() == result.model_dump()
    assert remote.await_count == 1


@pytest.mark.asyncio
async def test_bootstrap_never_fabricates_state_from_stale_or_ambiguous_evidence(monkeypatch):
    monkeypatch.setattr(
        ui_public_services,
        "fetch_site_catalog_v2",
        AsyncMock(side_effect=SiteCatalogV2Unavailable("offline")),
    )
    monkeypatch.setattr(
        ui_public_services,
        "load_projected_snapshot",
        lambda: project_site_catalog_v2(v2_catalog(entity("garage", title="Garage"))),
    )
    monkeypatch.setitem(ui_public_services._backstage_backoff, "retry_after", 0.0)
    monkeypatch.setattr(
        "nabla.api.health_board.get_health_board_snapshot",
        AsyncMock(
            return_value={
                "state": "fresh",
                "homelab": {
                    "services": [
                        {"id": "garage", "state": "ok"},
                        {"id": "garage", "state": "fail"},
                    ],
                },
            },
        ),
    )
    ambiguous = await ui_public_services.get_public_ui_services(None)
    assert len(ambiguous.services) == 1
    assert ambiguous.services[0].state == "unknown"
    assert ambiguous.catalogSource == "bootstrap-snapshot"


@pytest.mark.asyncio
async def test_slow_backstage_falls_back_to_bounded_public_bootstrap(monkeypatch):
    """A cold external catalog must not block the anonymous landing."""

    async def never_catalog():
        await asyncio.Event().wait()

    monkeypatch.setattr(ui_public_services, "fetch_site_catalog_v2", never_catalog)
    monkeypatch.setattr(ui_public_services, "_PUBLIC_CATALOG_DEADLINE_SECONDS", 0.01)
    monkeypatch.setattr(ui_public_services, "_PUBLIC_BOARD_DEADLINE_SECONDS", 0.01)
    monkeypatch.setitem(ui_public_services._backstage_backoff, "retry_after", 0.0)
    monkeypatch.setattr(
        ui_public_services,
        "load_projected_snapshot",
        lambda: project_site_catalog_v2(v2_catalog(entity("garage", title="Garage"))),
    )
    monkeypatch.setattr(
        "nabla.api.health_board.get_health_board_snapshot",
        AsyncMock(return_value={"state": "pending"}),
    )
    result = await asyncio.wait_for(ui_public_services.get_public_ui_services(None), 0.3)
    assert result.catalogSource == "bootstrap-snapshot"
    assert result.boardState == "pending"
    assert {s.name: s.state for s in result.services} == {"Garage": "unknown"}
    assert ui_public_services._backstage_backoff["retry_after"] > 0


@pytest.mark.asyncio
async def test_slow_cached_health_snapshot_returns_unknown_public_states(monkeypatch):
    """Never serialize stale cached health as a verified operational state."""

    async def never_board(_request):
        await asyncio.Event().wait()

    monkeypatch.setattr(
        ui_public_services,
        "fetch_site_catalog_v2",
        AsyncMock(return_value=_catalog()),
    )
    monkeypatch.setattr(
        "nabla.api.health_board.get_health_board_snapshot",
        never_board,
    )
    monkeypatch.setattr(ui_public_services, "_PUBLIC_BOARD_DEADLINE_SECONDS", 0.01)
    monkeypatch.setitem(ui_public_services._backstage_backoff, "retry_after", 0.0)
    result = await asyncio.wait_for(ui_public_services.get_public_ui_services(None), 0.3)
    assert result.catalogSource == "backstage-v2"
    assert result.boardState == "pending"
    assert all(s.state == "unknown" for s in result.services)


def test_cached_board_never_keeps_green_after_probe_freshness_deadline():
    source = {
        "state": "fresh",
        "age_seconds": 180,
        "homelab": {
            "services": [
                {
                    "id": "garage",
                    "effective_state": "ok",
                    "probe_age_seconds": 15,
                    "probe_stale_after_seconds": 120,
                    "probe_stale": False,
                },
            ],
        },
    }
    state, statuses = verified_health_by_service_id(source)
    assert state == "fresh"
    assert statuses == {"garage": "unknown"}

    source["age_seconds"] = 30
    assert verified_health_by_service_id(source)[1] == {"garage": "ok"}


@pytest.mark.asyncio
async def test_stale_public_peek_keeps_sanitized_rows_with_probe_clocks(monkeypatch):
    await health_board.reset_health_board_cache()
    rows = [
        {
            "id": "garage",
            "effective_state": "ok",
            "probe_age_seconds": 5.0,
            "probe_stale_after_seconds": 300.0,
            "url": "https://172.17.0.24:3900",
        },
        {"id": "redis", "state": "ok", "probe_age_seconds": float("nan"), "probe_stale_after_seconds": True},
    ]
    monkeypatch.setattr(health_board, "_cached_snapshot", {"homelab": {"services": rows}})
    monkeypatch.setattr(health_board, "_cached_at", time.monotonic() - 70)
    monkeypatch.setattr(health_board, "_ttl_seconds", lambda: 30.0)
    peek = await health_board.peek_public_health_board_snapshot(None)
    assert peek["state"] == "stale"
    assert peek["age_seconds"] >= 70
    assert peek["homelab"]["services"] == [
        {"id": "garage", "effective_state": "ok", "probe_age_seconds": 5.0, "probe_stale_after_seconds": 300.0},
        {"id": "redis", "state": "ok"},
    ]
    assert "172.17" not in str(peek)
    # The garage probe is 75 s old against a 300 s limit: still a real state.
    assert verified_health_by_service_id(peek) == ("stale", {"garage": "ok", "redis": "unknown"})
    await health_board.reset_health_board_cache()


@pytest.mark.asyncio
async def test_relay_updates_unique_titles_even_when_other_titles_collide(monkeypatch):
    """A duplicate human title is not a reason to discard unrelated H05 evidence."""
    catalog = SiteArchitectureCatalogV2.model_validate(
        v2_catalog(
            entity("garage", title="Shared"),
            entity("postgres", title="Shared"),
            entity("gatus", title="Gatus"),
        ),
    )
    projected = project_public_ui_services(catalog, {"state": "pending"})
    monkeypatch.setattr(
        ui_public_services.public_status_relay,
        "read_states",
        AsyncMock(return_value=({"garage": "inactive", "postgres": "fail", "gatus": "warn"}, 5.0)),
    )

    result = await ui_public_services._with_relayed_states(projected, catalog)
    assert sorted((item.name, item.state) for item in result.services) == [
        ("Gatus", "warn"),
        ("Shared", "unknown"),
        ("Shared", "unknown"),
    ]
    assert len(result.services) == 3  # Signed "inactive" cannot hide an ambiguous title.
    assert result.boardState == "fresh"
    assert (result.relayRows, result.relayAgeSeconds) == (3, 5)


@pytest.mark.asyncio
async def test_relay_skips_duplicate_entity_ids_without_losing_unique_service(monkeypatch):
    """Same metadata.name across kinds never grants one service another verdict."""
    catalog = SiteArchitectureCatalogV2.model_validate(
        v2_catalog(
            entity("shared", kind="Component", title="Component name"),
            entity("shared", kind="Resource", title="Resource name"),
            entity("gatus", title="Gatus"),
        ),
    )
    projected = project_public_ui_services(catalog, {"state": "pending"})
    monkeypatch.setattr(
        ui_public_services.public_status_relay,
        "read_states",
        AsyncMock(return_value=({"shared": "fail", "gatus": "ok"}, 2.0)),
    )

    result = await ui_public_services._with_relayed_states(projected, catalog)
    assert {item.name: item.state for item in result.services} == {
        "Component name": "unknown",
        "Resource name": "unknown",
        "Gatus": "ok",
    }
    assert result.boardState == "fresh"


@pytest.mark.parametrize(("age", "expected"), [(10.0, "fresh"), (3600.0, "stale")])
@pytest.mark.asyncio
async def test_relayed_lan_state_older_than_fresh_window_is_stale(monkeypatch, age, expected):
    """A sparse Hobby-budget relay keeps old LAN states as history only."""
    catalog = _catalog()
    monkeypatch.setitem(ui_public_services._backstage_backoff, "retry_after", 0.0)
    monkeypatch.setattr(ui_public_services, "fetch_site_catalog_v2", AsyncMock(return_value=catalog))
    monkeypatch.setattr(ui_public_services, "_public_board_reader", AsyncMock(return_value={"state": "pending"}))
    monkeypatch.setattr(ui_public_services, "fastapi_cloud_runtime_detected", lambda _host: True)
    monkeypatch.setenv("FASTAPI_CLOUD_PUBLIC_LIGHT_PROBES_ENABLED", "false")
    monkeypatch.setattr(
        ui_public_services.public_status_relay,
        "read_states",
        AsyncMock(return_value=({"garage": "ok"}, age)),
    )
    monkeypatch.setattr(ui_public_services, "write_public_directory_redis", AsyncMock())
    result = await ui_public_services.get_public_ui_services(None)
    assert {item.name: item.state for item in result.services}["Garage"] == "ok"
    assert result.boardState == expected
    # La recette H05 distingue un relais appliqué d'un « fresh » de sondes publiques.
    assert (result.relayRows, result.relayAgeSeconds) == (1, int(age))


@pytest.mark.parametrize(("age", "expected"), [(10.0, "fresh"), (3600.0, "stale")])
@pytest.mark.asyncio
async def test_cold_cloud_replica_first_page_uses_redis_light_samples(monkeypatch, age, expected):
    """After scale-to-zero the first anonymous page is not 217 UNKNOWN."""
    catalog = _catalog()
    monkeypatch.setitem(ui_public_services._backstage_backoff, "retry_after", 0.0)
    monkeypatch.setattr(ui_public_services, "fetch_site_catalog_v2", AsyncMock(return_value=catalog))
    monkeypatch.setattr(ui_public_services, "_public_board_reader", AsyncMock(return_value={"state": "pending"}))
    monkeypatch.setattr(ui_public_services, "fastapi_cloud_runtime_detected", lambda _host: True)
    monkeypatch.setattr(ui_public_services, "fetch_catalog_v2_source", AsyncMock(side_effect=TimeoutError))
    monkeypatch.setattr(ui_public_services.public_status_relay, "read_states", AsyncMock(return_value=({}, 0.0)))
    monkeypatch.setattr(ui_public_services, "write_public_directory_redis", AsyncMock())
    light = ui_public_services.public_status_light
    light.reset_light_public_checks()

    class StoredSamples:
        async def hgetall(self, key):
            assert key == light._REDIS_PREFIX + catalog.catalogRevision
            return {b"component:default/garage": f"{1_000_000 - age:.0f} ok".encode()}

    monkeypatch.setattr(light, "resolve_redis_client", StoredSamples)
    monkeypatch.setattr(light.time, "time", lambda: 1_000_000.0)
    try:
        result = await ui_public_services.get_public_ui_services(None)
    finally:
        light.reset_light_public_checks()
    assert {item.name: item.state for item in result.services} == {"Garage": "ok", "postgres": "unknown"}
    assert result.boardState == expected
    # « fresh » sans relais : zéro ligne relayée, âge absent (jamais 0).
    assert (result.relayRows, result.relayAgeSeconds) == (0, None)


@pytest.mark.asyncio
async def test_relayed_inactive_service_is_dropped_from_the_cloud_view(monkeypatch):
    """Only TrueNAS sees "not deployed": Cloud hides it as TrueNAS does."""
    catalog = _catalog()
    monkeypatch.setitem(ui_public_services._backstage_backoff, "retry_after", 0.0)
    monkeypatch.setattr(ui_public_services, "fetch_site_catalog_v2", AsyncMock(return_value=catalog))
    monkeypatch.setattr(ui_public_services, "_public_board_reader", AsyncMock(return_value={"state": "pending"}))
    monkeypatch.setattr(ui_public_services, "fastapi_cloud_runtime_detected", lambda _host: True)
    monkeypatch.setenv("FASTAPI_CLOUD_PUBLIC_LIGHT_PROBES_ENABLED", "false")
    monkeypatch.setattr(
        ui_public_services.public_status_relay,
        "read_states",
        AsyncMock(return_value=({"garage": "inactive", "postgres": "ok"}, 10.0)),
    )
    monkeypatch.setattr(ui_public_services, "write_public_directory_redis", AsyncMock())
    result = await ui_public_services.get_public_ui_services(None)
    assert {item.name: item.state for item in result.services} == {"postgres": "ok"}
    assert result.boardState == "fresh"


def _declared(state: str | None, name: str = "sentry-consumer", title: str = "Sentry Consumer") -> SiteV2Entity:
    labels = {"albandrieu.com/operational-state": state} if state else None
    return SiteV2Entity(
        kind="Component",
        entityRef=f"component:default/{name}",
        sourcePath="apps/sentry/catalog-info.yaml",
        metadata=SiteV2Metadata(name=name, title=title, labels=labels),
        spec={"type": "service"},
    )


@pytest.mark.parametrize(
    ("declared", "observed", "kept"),
    [
        ("disabled", "unknown", False),  # Attendu hors service et jamais observé : pas un « unknown ».
        ("planned", "unknown", False),
        ("retired", "unknown", False),
        ("disabled", "ok", True),  # Vu en marche : la dérive du catalogue reste visible.
        ("disabled", "fail", True),  # Une panne observée n'est jamais masquée.
        ("active", "unknown", True),  # Un service actif sans preuve reste « unknown ».
        (None, "unknown", True),
    ],
)
def test_unobserved_declared_off_service_is_dropped_only_when_unknown(declared, observed, kept):
    catalog = SiteArchitectureCatalogV2(catalogRevision="sha256:" + "a" * 64, entities=[_declared(declared)])
    projected = ui_public_services.PublicUiServices(
        catalogRevision=catalog.catalogRevision,
        boardState="fresh",
        services=[ui_public_services.PublicUiService(name="Sentry Consumer", kind="Component", state=observed)],
    )
    result = ui_public_services._drop_unobserved_declared_off(projected, catalog)
    assert [s.name for s in result.services] == (["Sentry Consumer"] if kept else [])


def test_declared_off_filter_ignores_ambiguous_titles():
    # Deux entités au même titre : impossible de savoir laquelle est hors service.
    catalog = SiteArchitectureCatalogV2(
        catalogRevision="sha256:" + "a" * 64,
        entities=[_declared("disabled", name="a"), _declared("active", name="b")],
    )
    projected = ui_public_services.PublicUiServices(
        catalogRevision=catalog.catalogRevision,
        boardState="fresh",
        services=[ui_public_services.PublicUiService(name="Sentry Consumer", kind="Component", state="unknown")],
    )
    assert len(ui_public_services._drop_unobserved_declared_off(projected, catalog).services) == 1


@pytest.mark.asyncio
async def test_degraded_reads_project_the_packaged_catalog_once(monkeypatch):
    """Anonymous traffic during a Backstage outage must not revalidate the whole graph."""
    calls = []
    project = site_architecture_catalog.project_site_catalog_v2
    site_architecture_catalog.load_catalog_snapshot()
    site_architecture_catalog.load_projected_snapshot.cache_clear()
    monkeypatch.setattr(site_architecture_catalog, "project_site_catalog_v2", lambda raw: calls.append(1) or project(raw))
    monkeypatch.setattr(ui_public_services, "fetch_site_catalog_v2", AsyncMock(side_effect=SiteCatalogV2Unavailable("offline")))
    monkeypatch.setattr("nabla.api.health_board.get_health_board_snapshot", AsyncMock(return_value={"state": "pending"}))
    monkeypatch.setitem(ui_public_services._backstage_backoff, "retry_after", 0.0)
    first, second = [await ui_public_services.get_public_ui_services(None) for _ in range(2)]
    assert first == second
    assert first.catalogSource == "bootstrap-snapshot" and len(first.services) > 100
    assert len(calls) == 1
