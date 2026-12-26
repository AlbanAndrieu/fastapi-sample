"""Catalog-declared status sources fill only rows that no probe confirmed."""

from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest

from nabla.api.homelab_runtime_models import ObservedApp, TrueNASRuntimeSnapshot
from nabla.api.homelab_status_sources import apply_catalog_lifecycle, apply_status_sources, prometheus_values, status_sources
from nabla.settings.observability import HomelabPrometheusSettings

RUNTIME = TrueNASRuntimeSnapshot(
    observed_at="2026-11-29T14:00:00+00:00",
    configured=True,
    reachable=True,
    apps=[
        ObservedApp(app_id="cloudflared", name="cloudflared", state="RUNNING"),
        ObservedApp(app_id="home-assistant", name="home-assistant", state="STOPPED"),
    ],
)


def _entity(name: str, source: str, kind: str = "resource") -> dict:
    return {
        "entityRef": f"{kind}:default/{name}",
        "metadata": {"name": name, "title": name.title(), "annotations": {"albandrieu.com/status-source": source}},
    }


CATALOG = {
    "entities": [
        _entity("workstation", "prometheus:workstation_node"),
        _entity("docker", "truenas:docker"),
        _entity("cloudflare-tunnel", "truenas-app:cloudflared"),
        _entity("home-assistant", "truenas-app:home-assistant", "component"),
        _entity("postgresbackup", "job", "component"),
        _entity("cf-bouncer", "crowdsec-bouncer:cloudflare-worker-bouncer", "component"),
        _entity("router", "gatus:r7000"),
        _entity("bad", 'prometheus:x"}or vector(1)'),
        {"entityRef": "component:default/plain", "metadata": {"name": "plain"}},
    ],
}


def test_planned_disabled_or_retired_entities_are_not_probed() -> None:
    catalog = {"entities": [_entity("opensearch-security", "prometheus:opensearch-security"), _entity("old-job", "job")]}
    for state in ("planned", "disabled", "retired"):
        for entity in catalog["entities"]:
            entity["metadata"]["labels"] = {"albandrieu.com/operational-state": state}
        # The exporter of a planned service reports up=0: never a FAIL row.
        assert set(status_sources(catalog)) == {"old-job"}
    catalog["entities"][0]["metadata"]["labels"] = {"albandrieu.com/operational-state": "active"}
    assert "opensearch-security" in status_sources(catalog)


def test_only_valid_declared_sources_are_read() -> None:
    sources = status_sources(CATALOG)
    assert set(sources) == {"workstation", "docker", "cloudflare-tunnel", "home-assistant", "postgresbackup", "cf-bouncer", "router"}
    assert sources["workstation"] == {
        "kind": "prometheus",
        "target": "workstation_node",
        "entity_ref": "resource:default/workstation",
        "name": "Workstation",
    }
    assert status_sources(None) == {}


def test_sources_fill_unknown_rows_and_add_missing_ones() -> None:
    rows = [
        {"id": "workstation", "state": "unknown", "entity_ref": "resource:default/workstation"},
        {"id": "home-assistant", "state": "ok", "entity_ref": "component:default/home-assistant"},
    ]
    result = {
        row["id"]: row
        for row in apply_status_sources(
            rows,
            status_sources(CATALOG),
            values={"prometheus:workstation_node": 1.0, "crowdsec-bouncer:cloudflare-worker-bouncer": 12.0},
            runtime=RUNTIME,
        )
    }
    assert result["workstation"]["state"] == "ok"
    assert result["workstation"]["status_source"] == "prometheus up{job=workstation_node}=1"
    assert result["docker"]["state"] == "ok"
    assert result["cloudflare-tunnel"]["state"] == "ok"
    # A probed row is never overridden by declared evidence.
    assert result["home-assistant"]["state"] == "ok"
    assert result["postgresbackup"]["not_deployed"] is True
    assert result["cf-bouncer"]["state"] == "ok"
    assert result["cf-bouncer"]["status_source"] == "crowdsec LAPI pulls by cloudflare-worker-bouncer in 15m=12"


def test_down_job_or_stopped_app_fails_and_no_answer_stays_unknown() -> None:
    sources = status_sources(CATALOG)
    rows = apply_status_sources([], sources, values={"prometheus:workstation_node": 0.0, "crowdsec-bouncer:cloudflare-worker-bouncer": 0.0}, runtime=RUNTIME)
    by_id = {row["id"]: row for row in rows}
    assert by_id["workstation"]["state"] == "fail"
    assert by_id["home-assistant"]["state"] == "fail"
    assert by_id["cf-bouncer"]["state"] == "fail"
    unreachable = RUNTIME.model_copy(update={"reachable": False})
    rows = apply_status_sources([{"id": "workstation", "state": "unknown"}], sources, values={}, runtime=unreachable)
    assert {row["id"]: row["state"] for row in rows}["workstation"] == "unknown"
    stale = RUNTIME.model_copy(update={"stale": True})
    assert {r["id"]: r["state"] for r in apply_status_sources([], sources, values={}, runtime=stale)}["docker"] == "unknown"


@pytest.mark.asyncio
async def test_prometheus_values_use_one_fixed_query_per_kind() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        query = request.url.params["query"]
        seen.append(query)
        if query.startswith("min by (job)"):
            result = [{"metric": {"job": "workstation_node"}, "value": [0, "1"]}, {"metric": {"job": "other"}, "value": [0, "1"]}]
        elif query.startswith("min by (nabla_service_id)"):
            result = [{"metric": {"nabla_service_id": "r7000"}, "value": [0, "0"]}]
        else:
            result = [{"metric": {"bouncer": "cloudflare-worker-bouncer"}, "value": [0, "3"]}]
        return httpx.Response(200, json={"status": "success", "data": {"resultType": "vector", "result": result}})

    settings = HomelabPrometheusSettings(_env_file=None, homelab_prometheus_url="http://prometheus.test:9090")
    sources = status_sources(CATALOG)
    async with httpx.AsyncClient(base_url=settings.base_url, transport=httpx.MockTransport(handler)) as client:
        values = await prometheus_values(sources, settings=settings, client=client)
    assert values == {"prometheus:workstation_node": 1.0, "crowdsec-bouncer:cloudflare-worker-bouncer": 3.0, "gatus:r7000": 0.0}
    assert seen == [
        'sum by (bouncer) (increase(cs_lapi_bouncer_requests_total{bouncer=~"cloudflare-worker-bouncer"}[15m]))',
        'min by (nabla_service_id) (gatus_results_endpoint_success{nabla_service_id=~"r7000"})',
        'min by (job) (up{job=~"workstation_node"})',
    ]
    unconfigured = HomelabPrometheusSettings(_env_file=None, homelab_prometheus_url=None)
    assert await prometheus_values(sources, settings=unconfigured) == {}


def test_stopped_disabled_app_without_route_is_not_deployed() -> None:
    catalog = {"entities": [_entity("emby", "job", "component"), _entity("immich", "job", "component"), _entity("bazarr", "job", "component")]}
    for entity, state in zip(catalog["entities"], ("disabled", "planned", "active"), strict=True):
        entity["metadata"]["labels"] = {"albandrieu.com/operational-state": state}
    rows = [
        {"id": "emby", "entity_ref": "component:default/emby", "state": "fail", "local_state": "fail", "runtime_state": "STOPPED"},
        {"id": "immich", "state": "ok", "entity_ref": "component:default/immich"},
        {"id": "bazarr", "state": "fail", "entity_ref": "component:default/bazarr"},
    ]
    result = {row["id"]: row for row in apply_catalog_lifecycle(rows, catalog)}
    assert result["emby"] | {} == {**rows[0], "state": "unknown", "local_state": "unknown", "lifecycle": "disabled", "not_deployed": True}
    # A disabled entity that still answers keeps its evidence; an active one keeps its FAIL.
    assert result["immich"]["state"] == "ok"
    assert result["bazarr"]["state"] == "fail"
    assert rows[0]["state"] == "fail"  # input rows are not mutated


def test_night_app_without_route_is_scheduled_off_window_only() -> None:
    entity = _entity("bitcoind", "job", "component")
    entity["metadata"]["labels"] = {"albandrieu.com/operational-state": "active", "albandrieu.com/operational-schedule": "night"}
    rows = [{"id": "bitcoind", "entity_ref": "component:default/bitcoind", "state": "fail", "runtime_state": "STOPPED"}]
    # Monday 30/11/2026: night window is 01:00-07:00 Europe/Paris, Monday to Saturday.
    noon = datetime(2026, 11, 30, 11, 0, tzinfo=timezone.utc)
    night = datetime(2026, 11, 30, 2, 0, tzinfo=timezone.utc)
    assert apply_catalog_lifecycle(rows, {"entities": [entity]}, noon)[0]["state"] == "scheduled"
    # Inside its window a stopped night App is a real failure.
    assert apply_catalog_lifecycle(rows, {"entities": [entity]}, night)[0]["state"] == "fail"
    # A stopped App can leave no row: scheduled off-window, never invented inside the window.
    assert len(apply_catalog_lifecycle(rows, {"entities": [entity]}, noon)) == 1
    [added] = apply_catalog_lifecycle([], {"entities": [entity]}, noon)
    assert (added["id"], added["state"], added["schedule"]) == ("bitcoind", "scheduled", "night")
    assert apply_catalog_lifecycle([], {"entities": [entity]}, night) == []
    entity["metadata"]["labels"]["albandrieu.com/operational-state"] = "retired"
    assert apply_catalog_lifecycle([], {"entities": [entity]}, noon) == []


def test_gatus_monitors_confirm_only_services_without_a_probe() -> None:
    sources = status_sources(CATALOG)

    def router(rows: list[dict], values: dict[str, float]) -> dict:
        return {row["id"]: row for row in apply_status_sources(rows, sources, values=values, runtime=RUNTIME)}.get("router", {})

    passing = router([], {"gatus:r7000": 1.0})
    assert (passing["state"], passing["status_source"]) == ("ok", "gatus monitors of r7000=1")
    assert router([], {"gatus:r7000": 0.0})["state"] == "fail"
    # No Gatus result is no evidence, and a direct probe always wins.
    assert router([], {}) == {}
    assert router([{"id": "router", "state": "fail"}], {"gatus:r7000": 1.0})["state"] == "fail"


def test_kubernetes_readiness_reuses_catalogue_gatus_binding() -> None:
    entity = _entity("keycloak", "", "component")
    entity["x-nabla"] = {
        "runtime": {"provider": "kubernetes", "namespace": "keycloak", "workload": "keycloak"},
        "telemetry": {"gatusMonitorIds": ["keycloak"], "prometheusJobs": ["keycloak"]},
    }
    sources = status_sources({"entities": [entity]})
    assert sources["keycloak"]["kind"] == "gatus"
    [row] = apply_status_sources(
        [{"id": "keycloak", "state": "unknown"}],
        sources,
        values={"gatus:keycloak": 1.0},
        runtime=RUNTIME,
    )
    assert row["state"] == "ok"
    assert row["status_source"] == "gatus monitors of keycloak=1"
    assert "runtime_state" not in row
