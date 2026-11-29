"""Catalog-declared status sources fill only rows that no probe confirmed."""

from __future__ import annotations

import httpx
import pytest

from nabla.api.homelab_runtime_models import ObservedApp, TrueNASRuntimeSnapshot
from nabla.api.homelab_status_sources import apply_status_sources, prometheus_up_by_job, status_sources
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
        _entity("bad", 'prometheus:x"}or vector(1)'),
        {"entityRef": "component:default/plain", "metadata": {"name": "plain"}},
    ],
}


def test_only_valid_declared_sources_are_read() -> None:
    sources = status_sources(CATALOG)
    assert set(sources) == {"workstation", "docker", "cloudflare-tunnel", "home-assistant", "postgresbackup"}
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
    result = {row["id"]: row for row in apply_status_sources(rows, status_sources(CATALOG), up={"workstation_node": 1.0}, runtime=RUNTIME)}
    assert result["workstation"]["state"] == "ok"
    assert result["workstation"]["status_source"] == "prometheus up{job=workstation_node}=1"
    assert result["docker"]["state"] == "ok"
    assert result["cloudflare-tunnel"]["state"] == "ok"
    # A probed row is never overridden by declared evidence.
    assert result["home-assistant"]["state"] == "ok"
    assert result["postgresbackup"]["not_deployed"] is True


def test_down_job_or_stopped_app_fails_and_no_answer_stays_unknown() -> None:
    sources = status_sources(CATALOG)
    rows = apply_status_sources([], sources, up={"workstation_node": 0.0}, runtime=RUNTIME)
    by_id = {row["id"]: row for row in rows}
    assert by_id["workstation"]["state"] == "fail"
    assert by_id["home-assistant"]["state"] == "fail"
    unreachable = RUNTIME.model_copy(update={"reachable": False})
    rows = apply_status_sources([{"id": "workstation", "state": "unknown"}], sources, up={}, runtime=unreachable)
    assert {row["id"]: row["state"] for row in rows}["workstation"] == "unknown"
    stale = RUNTIME.model_copy(update={"stale": True})
    assert {r["id"]: r["state"] for r in apply_status_sources([], sources, up={}, runtime=stale)}["docker"] == "unknown"


@pytest.mark.asyncio
async def test_prometheus_up_uses_one_fixed_query() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.params["query"])
        result = [{"metric": {"job": "workstation_node"}, "value": [0, "1"]}, {"metric": {"job": "other"}, "value": [0, "1"]}]
        return httpx.Response(200, json={"status": "success", "data": {"resultType": "vector", "result": result}})

    settings = HomelabPrometheusSettings(_env_file=None, homelab_prometheus_url="http://prometheus.test:9090")
    async with httpx.AsyncClient(base_url=settings.base_url, transport=httpx.MockTransport(handler)) as client:
        assert await prometheus_up_by_job({"workstation_node"}, settings=settings, client=client) == {"workstation_node": 1.0}
    assert seen == ['min by (job) (up{job=~"workstation_node"})']
    unconfigured = HomelabPrometheusSettings(_env_file=None, homelab_prometheus_url=None)
    assert await prometheus_up_by_job({"workstation_node"}, settings=unconfigured) == {}
