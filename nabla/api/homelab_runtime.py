# ruff: noqa: PLW0603 -- cache state is intentionally process-local.
"""TrueNAS runtime observation and reconciliation with code-owned declarations."""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

from nabla.api.catalog_resource_model import (
    ReconciliationState,
    reconciliation_condition,
)
from nabla.api.catalog_routes import fetch_catalog_routes
from nabla.api.homelab_runtime_models import (
    ObservedApp,
    ObservedContainer,
    TrueNASRuntimeSnapshot,
    observed_app as _observed_app,
)
from nabla.api.homelab_declared import (
    DeclaredService,
    RuntimeBinding,
    fetch_runtime_service_catalog_v2,
)
from nabla.api.homelab_topology import fetch_homelab_topology
from nabla.api.platform_health_diagnostics import short_error as _short_error, utc_now
from nabla.integrations.truenas_client import build_truenas_adapter
from nabla.settings.health_runtime import HealthRuntimeSettings

_TRUENAS_RESET_RETRY_DELAY_SECONDS = 0.2
_TRUENAS_MAX_ATTEMPTS = 3
_RUNTIME_CACHE_LOCK = threading.Lock()
_RUNTIME_CACHE: TrueNASRuntimeSnapshot | None = None
_RUNTIME_CACHE_EXPIRES_AT = 0.0


def _runtime_cache_ttl_seconds() -> float:
    """Read the bounded runtime cache TTL through typed settings."""
    return HealthRuntimeSettings().truenas_runtime_cache_ttl_seconds


def runtime_snapshot_from_health_api(
    api_result: dict[str, Any] | None,
    *,
    observed_at: str | None = None,
) -> TrueNASRuntimeSnapshot | None:
    """Reuse app.query evidence already collected by the TrueNAS health probe."""
    if not isinstance(api_result, dict):
        return None

    source = api_result
    apps = source.get("apps")
    stale = api_result.get("stale") is True
    if not isinstance(apps, list):
        last_good = api_result.get("last_good")
        if isinstance(last_good, dict) and isinstance(last_good.get("apps"), list):
            source = last_good
            apps = last_good["apps"]
            stale = True
    if not isinstance(apps, list):
        return None

    timestamp = str(source.get("last_success_at") or "").strip() or str(api_result.get("last_success_at") or "").strip() or str(observed_at or "").strip() or utc_now()
    return TrueNASRuntimeSnapshot(
        observed_at=timestamp,
        configured=True,
        reachable=True,
        stale=stale,
        apps=[_observed_app(app) for app in apps if isinstance(app, dict)],
        error=(str(api_result.get("error") or "").strip() or None if stale else None),
    )


def _list_apps_with_reset_retry(adapter: Any) -> list[dict[str, Any]]:
    """Retry bounded transient peer resets without hiding persistent failures."""
    for attempt in range(1, _TRUENAS_MAX_ATTEMPTS + 1):
        try:
            return adapter.list_apps()
        except Exception as exc:
            transient = (
                isinstance(
                    exc,
                    (ConnectionError, TimeoutError),
                )
                or "timeout" in exc.__class__.__name__.casefold()
            )
            if not transient or attempt == _TRUENAS_MAX_ATTEMPTS:
                raise
            time.sleep(_TRUENAS_RESET_RETRY_DELAY_SECONDS * attempt)
    raise RuntimeError("unreachable TrueNAS retry state")


def observe_truenas_runtime() -> TrueNASRuntimeSnapshot:
    """Read app.query through the official client without exposing credentials."""
    observed_at = utc_now()
    adapter = build_truenas_adapter()
    if adapter is None:
        return TrueNASRuntimeSnapshot(
            observed_at=observed_at,
            configured=False,
            reachable=False,
            error="TrueNAS API credentials are not configured",
        )
    try:
        apps = [_observed_app(app) for app in _list_apps_with_reset_retry(adapter)]
    except Exception as exc:
        return TrueNASRuntimeSnapshot(
            observed_at=observed_at,
            configured=True,
            reachable=False,
            error=_short_error(exc),
        )
    return TrueNASRuntimeSnapshot(
        observed_at=observed_at,
        configured=True,
        reachable=True,
        apps=apps,
    )


def _cached_truenas_runtime() -> TrueNASRuntimeSnapshot:
    """Share one TrueNAS observation across callers and retain the last known good snapshot."""
    global _RUNTIME_CACHE, _RUNTIME_CACHE_EXPIRES_AT

    now = time.monotonic()
    with _RUNTIME_CACHE_LOCK:
        if _RUNTIME_CACHE is not None and now < _RUNTIME_CACHE_EXPIRES_AT:
            return _RUNTIME_CACHE

        previous = _RUNTIME_CACHE
        refreshed = observe_truenas_runtime()
        ttl = _runtime_cache_ttl_seconds()
        _RUNTIME_CACHE_EXPIRES_AT = time.monotonic() + ttl

        if refreshed.reachable or previous is None or not previous.reachable:
            _RUNTIME_CACHE = refreshed
            return refreshed

        stale = previous.model_copy(
            update={
                "stale": True,
                "error": refreshed.error or "TrueNAS refresh failed; serving last known good snapshot",
            },
        )
        _RUNTIME_CACHE = stale
        return stale


def _reset_runtime_cache() -> None:
    """Reset module cache for deterministic tests."""
    global _RUNTIME_CACHE, _RUNTIME_CACHE_EXPIRES_AT
    with _RUNTIME_CACHE_LOCK:
        _RUNTIME_CACHE = None
        _RUNTIME_CACHE_EXPIRES_AT = 0.0


async def fetch_truenas_runtime() -> TrueNASRuntimeSnapshot:
    """Return the shared runtime snapshot without blocking the ASGI event loop."""
    return await asyncio.to_thread(_cached_truenas_runtime)


def match_runtime_binding(
    app: ObservedApp,
    binding: RuntimeBinding,
) -> tuple[bool, ObservedContainer | None]:
    app_identity_matched = False
    if binding.app_id:
        app_identity_matched = app.app_id == binding.app_id or app.name == binding.app_id
        if not app_identity_matched:
            return False, None
    if not binding.container_service:
        return True, None

    matches = [container for container in app.containers if container.service_name == binding.container_service]
    if matches:
        return True, matches[0]

    # A stopped TrueNAS App may expose no active_workloads/container details.
    # When appId already matched exactly, retain that stronger runtime identity
    # rather than splitting one stopped App into declared_only + observed_only.
    if app_identity_matched and not app.containers:
        return True, None
    return False, None


def _reconciliation_fields(state: ReconciliationState) -> dict[str, Any]:
    """Expose legacy reconciliation as an additive Kubernetes-style condition."""
    condition = reconciliation_condition(state)
    return {
        "reconciliation": state,
        "conditions": [
            condition.model_dump(mode="json", by_alias=True, exclude_none=True),
        ],
    }


def _reconcile_declared(
    service: DeclaredService,
    snapshot: TrueNASRuntimeSnapshot,
) -> tuple[dict[str, Any], set[str]]:
    binding = service.runtime
    base: dict[str, Any] = {
        "id": service.service_id,
        "name": service.name,
        "declared": True,
        "sourcePath": service.source_path,
        "composeService": service.compose_service,
        "runtimeBinding": (binding.model_dump(mode="json", by_alias=True, exclude_none=True) if binding is not None else None),
    }
    if service.criticality is not None:
        base["operationalCriticality"] = service.criticality
    if binding is None or binding.provider != "truenas-app":
        return {**base, **_reconciliation_fields("not_observed")}, set()
    if not snapshot.reachable:
        return {**base, **_reconciliation_fields("runtime_unknown")}, set()

    matches: list[tuple[ObservedApp, ObservedContainer | None]] = []
    for app in snapshot.apps:
        matched, container = match_runtime_binding(app, binding)
        if matched:
            matches.append((app, container))
    if not matches:
        return {**base, **_reconciliation_fields("on_demand" if service.compose_profiles else "declared_only")}, set()
    if len(matches) > 1:
        return {
            **base,
            **_reconciliation_fields("binding_conflict"),
            "matchingApps": [app.app_id for app, _ in matches],
        }, {app.app_id for app, _ in matches}

    app, container = matches[0]
    observed: dict[str, Any] = {
        "appId": app.app_id,
        "appName": app.name,
        "appState": app.state,
        "version": app.version,
        "humanVersion": app.human_version,
        "upgradeAvailable": app.upgrade_available,
    }
    if container is not None:
        observed["container"] = container.model_dump(exclude_none=True)
    fields = _reconciliation_fields("in_sync")
    # Identité réconciliée ≠ service démarré : condition distincte, sans toucher à in_sync.
    fields["conditions"].append(
        _running_condition(
            app,
            container,
            on_demand=bool(service.compose_profiles),
            requires_container=bool(binding.container_service),
            stale=snapshot.stale,
        ),
    )
    return {
        **base,
        **fields,
        "observed": observed,
    }, {app.app_id}


def _running_condition(
    app: ObservedApp,
    container: ObservedContainer | None,
    *,
    on_demand: bool,
    requires_container: bool,
    stale: bool,
) -> dict[str, str]:
    """Describe observed runtime, never infer container health or freshness."""
    state = (app.state or "").upper()
    if stale:
        return {
            "type": "Running",
            "status": "Unknown",
            "reason": "StaleObservation",
            "message": "Last-known TrueNAS runtime state is stale.",
        }
    if state in {"DEPLOYING", "UNKNOWN", ""}:
        return {
            "type": "Running",
            "status": "Unknown",
            "reason": "Deploying" if state == "DEPLOYING" else "StateUnknown",
            "message": f"TrueNAS App state is {state or 'unknown'}.",
        }
    if state == "RUNNING":
        if requires_container and container is None:
            return {
                "type": "Running",
                "status": "Unknown",
                "reason": "ContainerUnobserved",
                "message": "Bound container has no runtime observation.",
            }
        if container is not None:
            container_state = (container.state or "").lower()
            if not container_state:
                return {
                    "type": "Running",
                    "status": "Unknown",
                    "reason": "ContainerStateUnknown",
                    "message": "Bound container state is unknown.",
                }
            if container_state != "running":
                return {
                    "type": "Running",
                    "status": "False",
                    "reason": "ContainerNotRunning",
                    "message": f"Bound container is {container_state}.",
                }
        message = "TrueNAS App and bound container are running." if container is not None else "TrueNAS App is running; no container binding required."
        return {"type": "Running", "status": "True", "reason": "Running", "message": message}
    if on_demand and state == "STOPPED":
        return {
            "type": "Running",
            "status": "False",
            "reason": "ComposeProfileStopped",
            "message": "TrueNAS App is stopped as expected for an on-demand Compose profile.",
        }
    return {
        "type": "Running",
        "status": "False",
        "reason": "AppNotRunning",
        "message": f"TrueNAS App state is {state}.",
    }


async def _catalog_membership_drift(
    declared_services: list[DeclaredService],
) -> dict[str, Any]:
    """Compare presentation, declared-runtime and topology membership without failing status."""
    try:
        presentation, topology = await asyncio.gather(
            fetch_catalog_routes(),
            fetch_homelab_topology(),
        )
    except Exception as exc:  # pragma: no cover - remote catalog/provider dependent
        return {
            "available": False,
            "error": _short_error(exc),
            "services": [],
        }

    # shortcut: services.json and service-topology.json are keyed by entity name; join on the full entity ref once P2.1.f re-sources them from Backstage.
    presentation_by_id = {route.entity_ref.split("/", 1)[1]: route.name for route in presentation}
    declared_by_id = {service.service_id: service.name for service in declared_services}
    topology_by_id = {node.id: node.name for node in topology.nodes}
    service_ids = sorted(
        set(presentation_by_id) | set(declared_by_id) | set(topology_by_id),
    )
    drift = []
    for service_id in service_ids:
        membership = {
            "presentation": service_id in presentation_by_id,
            "declared": service_id in declared_by_id,
            "topology": service_id in topology_by_id,
        }
        if len(set(membership.values())) == 1:
            continue
        drift.append(
            {
                "id": service_id,
                "name": (presentation_by_id.get(service_id) or declared_by_id.get(service_id) or topology_by_id.get(service_id) or service_id),
                **membership,
            },
        )

    return {
        "available": True,
        "presentationCount": len(presentation_by_id),
        "declaredCount": len(declared_by_id),
        "topologyCount": len(topology_by_id),
        "driftCount": len(drift),
        "services": drift,
    }


async def build_homelab_status_payload() -> dict[str, Any]:
    """Join declared services with TrueNAS runtime and surface configuration drift."""
    catalog_task = asyncio.create_task(fetch_runtime_service_catalog_v2())
    runtime_task = asyncio.create_task(fetch_truenas_runtime())
    catalog, runtime = await asyncio.gather(catalog_task, runtime_task)
    catalog_drift = await _catalog_membership_drift(catalog.services)

    rows: list[dict[str, Any]] = []
    matched_app_ids: set[str] = set()
    for service in catalog.services:
        row, app_ids = _reconcile_declared(service, runtime)
        rows.append(row)
        matched_app_ids.update(app_ids)

    # Unmatched Apps have an observed state, but no known operating policy.
    # Never count them as unexpected outages of declared services.
    observed_only = []
    for app in runtime.apps:
        if app.app_id in matched_app_ids:
            continue
        row: dict[str, Any] = {
            "id": f"truenas:{app.app_id}",
            "name": app.name,
            "declared": False,
            **_reconciliation_fields("observed_only"),
            "observed": {
                "appId": app.app_id,
                "appName": app.name,
                "appState": app.state,
                "version": app.version,
                "humanVersion": app.human_version,
                "upgradeAvailable": app.upgrade_available,
                "containers": [container.model_dump(exclude_none=True) for container in app.containers],
            },
        }
        row["conditions"].append(
            _running_condition(
                app,
                None,
                on_demand=False,
                requires_container=False,
                stale=runtime.stale or not runtime.reachable,
            ),
        )
        observed_only.append(row)

    reconciliation_counts = {
        state: sum(1 for row in rows if row.get("reconciliation") == state)
        for state in (
            "in_sync",
            "declared_only",
            "binding_conflict",
            "runtime_unknown",
            "not_observed",
            "on_demand",
        )
    }
    not_running = sorted(
        row["id"]
        for row in rows
        if any(
            condition.get("type") == "Running" and condition.get("status") == "False" and condition.get("reason") != "ComposeProfileStopped"
            for condition in row.get("conditions", [])
        )
    )
    unmapped_not_running = sum(
        1
        for row in observed_only
        if any(
            condition["type"] == "Running" and condition["status"] == "False"
            for condition in row["conditions"]
        )
    )
    drift_summary = {
        "unmappedNotRunning": unmapped_not_running,
        "notRunning": len(not_running),
        "notRunningServices": not_running,
        "inSync": reconciliation_counts["in_sync"],
        "declaredOnly": reconciliation_counts["declared_only"],
        "bindingConflicts": reconciliation_counts["binding_conflict"],
        "runtimeUnknown": reconciliation_counts["runtime_unknown"],
        "notObserved": reconciliation_counts["not_observed"],
        "onDemand": reconciliation_counts["on_demand"],
        "observedOnly": len(observed_only),
        "hasDrift": bool(
            reconciliation_counts["declared_only"] or reconciliation_counts["binding_conflict"] or observed_only,
        ),
    }

    return {
        "schemaVersion": 1,
        "checkedAt": runtime.observed_at,
        "catalogRevision": catalog.catalog_revision,
        "topologyVersion": 1,  # Independent operator-graph contract, not catalogue V1.
        "runtime": runtime.model_dump(mode="json", exclude_none=True),
        "services": rows,
        "observedOnly": observed_only,
        "driftSummary": drift_summary,
        "catalogDrift": catalog_drift,
    }
