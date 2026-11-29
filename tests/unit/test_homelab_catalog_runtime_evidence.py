"""Catalog components outside the topology get TrueNAS evidence; inactive ones are not counted."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from nabla.api.homelab_health_evidence import (
    _append_catalog_runtime_evidence,
    _catalog_runtime_candidates,
    _mark_inactive_topology_nodes,
)
from nabla.api.homelab_runtime_models import ObservedApp, ObservedContainer, TrueNASRuntimeSnapshot
from nabla.api.site_architecture_catalog import SiteArchitectureCatalogV2, SiteV2Entity, SiteV2Metadata
from nabla.api.ui_public_services import project_public_ui_services


def _entity(name: str, source: str, *, kind: str = "Component", lifecycle: str | None = None) -> SiteV2Entity:
    return SiteV2Entity(
        kind=kind,
        entityRef=f"{kind.lower()}:default/{name}",
        sourcePath=source,
        metadata=SiteV2Metadata(name=name),
        spec={"lifecycle": lifecycle} if lifecycle else {},
    )


def _catalog(*entities: SiteV2Entity) -> SiteArchitectureCatalogV2:
    return SiteArchitectureCatalogV2(catalogRevision="sha256:" + "b" * 64, entities=list(entities))


def _runtime(*apps: ObservedApp) -> TrueNASRuntimeSnapshot:
    return TrueNASRuntimeSnapshot(observed_at=datetime.now(timezone.utc).isoformat(), configured=True, reachable=True, apps=list(apps))


def test_candidates_follow_the_owning_app_directory() -> None:
    assert _catalog_runtime_candidates("sentry-snuba-replacer", "apps/sentry/catalog-info.yaml") == [("sentry", "snuba-replacer"), ("sentry", "snuba_replacer")]
    assert _catalog_runtime_candidates("emby", "catalog/catalog-info.yaml") == [("emby", None)]
    # A name unrelated to its app directory is never guessed.
    assert _catalog_runtime_candidates("cleanuparr", "apps/arr/catalog-info.yaml") == []


def test_sub_containers_and_unlisted_apps_receive_runtime_rows() -> None:
    runtime = _runtime(
        ObservedApp(
            app_id="sentry",
            name="sentry",
            state="RUNNING",
            containers=[ObservedContainer(service_name="snuba-replacer", state="running"), ObservedContainer(service_name="relay", state="crashed")],
        ),
        ObservedApp(app_id="redis", name="redis", state="RUNNING", containers=[ObservedContainer(service_name="redis_exporter", state="running")]),
        ObservedApp(app_id="emby", name="emby", state="STOPPED"),
    )
    catalog = _catalog(
        _entity("sentry-snuba-replacer", "apps/sentry/catalog-info.yaml"),
        _entity("sentry-relay", "apps/sentry/catalog-info.yaml"),
        _entity("redis-redis-exporter", "apps/redis/catalog-info.yaml"),
        _entity("emby", "catalog/catalog-info.yaml"),
        _entity("sentry-missing", "apps/sentry/catalog-info.yaml"),
        _entity("garage", "apps/garage/catalog-info.yaml"),
    )
    rows = _append_catalog_runtime_evidence([{"id": "garage", "state": "ok"}], catalog=catalog, runtime=runtime)
    states = {row["id"]: row["state"] for row in rows}
    assert states == {"garage": "ok", "sentry-snuba-replacer": "ok", "sentry-relay": "fail", "redis-redis-exporter": "ok", "emby": "fail"}
    projected = next(row for row in rows if row["id"] == "sentry-relay")
    assert projected["entity_ref"] == "component:default/sentry-relay"
    assert projected["probe_stale_after_seconds"] > 0


def test_inactive_services_are_excluded_from_public_counts() -> None:
    topology = SimpleNamespace(nodes=[SimpleNamespace(id="bazarr", name="Bazarr", status="planned"), SimpleNamespace(id="garage", name="Garage", status="active")])
    rows = _mark_inactive_topology_nodes(
        [{"id": "garage", "state": "ok"}, {"id": "radarr", "state": "unknown", "not_deployed": True}, {"id": "openarchiver", "state": "unknown", "lifecycle_state": "retired"}],
        topology=topology,
    )
    board = {"state": "fresh", "homelab": {"services": rows}}
    catalog = _catalog(
        _entity("garage", "apps/garage/catalog-info.yaml"),
        _entity("bazarr", "apps/bazarr/catalog-info.yaml"),
        _entity("radarr", "apps/radarr/catalog-info.yaml"),
        _entity("npm", "apps/npm/catalog-info.yaml", lifecycle="deprecated"),
        _entity("sonarr", "apps/sonarr/catalog-info.yaml"),
        _entity("openarchiver", "apps/openarchiver/catalog-info.yaml"),
    )
    services = {item.name: item.state for item in project_public_ui_services(catalog, board).services}
    # Planned, disabled and retired are not expected to run; a declared active service without evidence stays UNKNOWN.
    assert services == {"garage": "ok", "sonarr": "unknown"}
