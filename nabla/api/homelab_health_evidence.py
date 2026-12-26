"""Orchestrate multi-source homelab health reconciliation."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import time
from typing import Any, Iterable

from nabla.api.catalog_routes import CatalogRoute, fetch_catalog_routes
from nabla.api.health_probe_utils import cancel_unfinished_tasks
from nabla.api.homelab_declared import fetch_runtime_service_catalog_v2
from nabla.api.homelab_dependency_health import propagate_required_dependency_health
from nabla.api.homelab_exposure import enrich_service_exposure, observe_cloudflare_exposure
from nabla.api.homelab_performance import (
    HOMELAB_HEALTH_PERF_PHASES,
    record_homelab_phase,
    timed_homelab_phase,
)
from nabla.api.homelab_runtime import fetch_truenas_runtime, runtime_snapshot_from_health_api
from nabla.api.homelab_runtime_models import ObservedApp, ObservedContainer, TrueNASRuntimeSnapshot
from nabla.api.homelab_status_sources import apply_catalog_lifecycle, apply_status_sources, prometheus_values, status_sources
from nabla.api.homelab_service_health import build_reconciled_service_health, mark_not_deployed, mark_scheduled_off_window, observation_clock
from nabla.api.homelab_topology import fetch_homelab_topology, telemetry_catalogue
from nabla.api.pfsense_dns_observer import observe_pfsense_dns_posture
from nabla.json_shapes import as_dict, as_list


def _truenas_internal_hosts(services: Iterable[CatalogRoute]) -> frozenset[str]:
    return frozenset(service.backend_host for service in services if service.service_id == "truenas" and service.backend_host)


def _selected_truenas_endpoint_stage(payload: dict[str, Any]) -> dict[str, Any]:
    truenas = as_dict(payload.get("truenas"))
    diagnostics = as_dict(truenas.get("diagnostics"))
    public = as_dict(truenas.get("public"))
    configured_url = str(public.get("url") or diagnostics.get("target") or "TrueNAS")
    dns_stage = next(
        (stage for stage in diagnostics.get("stages", []) if isinstance(stage, dict) and stage.get("id") == "dns"),
        {},
    )
    resolved = [str(value) for value in dns_stage.get("resolved", []) if value]
    path_mode = str(diagnostics.get("path_mode") or "public_wan")
    detail_parts = [f"selected endpoint {configured_url}"]
    if resolved:
        detail_parts.append(f"resolved to {', '.join(resolved)}")
    if path_mode == "direct_lan":
        detail_parts.append("direct LAN; hostname retained for TLS/SNI verification")
    else:
        detail_parts.append("public/WAN path")
    return {
        "id": "selected_endpoint",
        "label": "TrueNAS target URL",
        "state": "ok",
        "detail": " · ".join(detail_parts),
        "target_url": configured_url,
        "resolved": resolved,
        "evidence": "runtime_route",
    }


def _pfsense_posture_stage(pfsense_dns: dict[str, Any]) -> dict[str, Any]:
    if pfsense_dns.get("authenticated_probes_enabled") is False:
        # FastAPI Cloud must not reach the pfSense REST API (WAN 10443 stays blocked).
        return {
            "id": "pfsense_lan_posture",
            "label": "pfSense LAN / DNS posture",
            "state": "expected",
            "detail": "expected by design: authenticated pfSense API probes are disabled on this runtime; posture is observed by the trusted homelab runtime",
            "evidence": "read_only_pfsense_api",
        }
    resolver = as_dict(pfsense_dns.get("resolver"))
    resolver_running = resolver.get("running")
    policy_state = str(pfsense_dns.get("policy_state") or "unknown")
    state = "fail" if policy_state == "fail" or resolver_running is False else "ok" if policy_state == "ok" else "warn"
    if resolver_running is True:
        unbound = "running"
    elif resolver_running is False:
        unbound = "stopped"
    else:
        unbound = "unknown"

    summary = as_dict(pfsense_dns.get("service_summary"))
    services = as_list(pfsense_dns.get("services"))
    stopped = [str(service.get("identity") or "service") for service in services if isinstance(service, dict) and service.get("runtime_state") == "stopped"]
    unknown = [str(service.get("identity") or "service") for service in services if isinstance(service, dict) and service.get("runtime_state") == "unknown"]
    filters = as_list(pfsense_dns.get("security_filters"))
    filter_text = ", ".join(f"{row.get('label') or row.get('id')}={row.get('state', 'unknown')}" for row in filters if isinstance(row, dict))

    details = [
        "out-of-band posture; pfSense is not on the direct TrueNAS LAN data path",
        f"Unbound={unbound}",
    ]
    if summary:
        details.append(
            f"services running={summary.get('running', 0)} stopped={summary.get('stopped', 0)} unknown={summary.get('unknown', 0)} total={summary.get('total', 0)}",
        )
    if stopped:
        details.append(f"stopped: {', '.join(stopped[:8])}")
    if unknown:
        details.append(f"unknown: {', '.join(unknown[:8])}")
    if filter_text:
        details.append(filter_text)
    if pfsense_dns.get("error_stage"):
        details.append(
            f"partial API evidence: {pfsense_dns['error_stage']} {pfsense_dns.get('error', 'unknown')}",
        )
    return {
        "id": "pfsense_lan_posture",
        "label": "pfSense LAN / DNS posture",
        "state": state,
        "detail": " · ".join(details),
        "evidence": "read_only_pfsense_api",
    }


def _cloudflare_posture_stage(
    cloudflare: dict[str, Any],
    *,
    path_mode: str,
) -> dict[str, Any]:
    confirmed = cloudflare.get("status_confirmed") is True
    configured = cloudflare.get("configured") is True
    tunnels = cloudflare.get("tunnels_observed")
    if confirmed:
        detail = f"Cloudflare inventory confirmed · {tunnels or 0} tunnel(s) observed"
        state = "ok"
    elif not configured:
        detail = "Cloudflare observer not configured; tunnel state is unknown"
        state = "warn"
    else:
        detail = str(
            cloudflare.get("warning") or "Cloudflare tunnel inventory could not be confirmed",
        )
        state = "warn"
    if path_mode == "direct_lan":
        detail += " · observational only; Cloudflare is not on the direct LAN data path"
    else:
        detail += " · observational only; cloudflared is not on the declared FastAPI Cloud → pfSense/HAProxy :7000 data path"
    return {
        "id": "cloudflare_tunnel_observation",
        "label": "Cloudflare Tunnel observation · not :7000 datapath",
        "state": state,
        "detail": detail,
        "evidence": "cloudflare_control_plane",
    }


def _enrich_truenas_flow(
    payload: dict[str, Any],
    *,
    pfsense_dns: dict[str, Any],
    cloudflare: dict[str, Any],
) -> dict[str, Any]:
    truenas = payload.get("truenas")
    if not isinstance(truenas, dict):
        return payload
    diagnostics = truenas.get("diagnostics")
    if not isinstance(diagnostics, dict):
        return payload

    stages = [dict(stage) for stage in diagnostics.get("stages", []) if isinstance(stage, dict)]
    stages = [
        stage
        for stage in stages
        if stage.get("id")
        not in {
            "selected_endpoint",
            "pfsense_lan_posture",
            "cloudflare_tunnel_observation",
        }
    ]
    stages.insert(0, _selected_truenas_endpoint_stage(payload))

    path_mode = str(diagnostics.get("path_mode") or "public_wan")
    if path_mode == "direct_lan":
        pfsense_stage = _pfsense_posture_stage(pfsense_dns)
        dns_index = next(
            (index for index, stage in enumerate(stages) if stage.get("id") == "dns"),
            0,
        )
        stages.insert(dns_index + 1, pfsense_stage)
    stages.append(_cloudflare_posture_stage(cloudflare, path_mode=path_mode))

    enriched_diagnostics = {**diagnostics, "stages": stages}
    enriched_truenas = {**truenas, "diagnostics": enriched_diagnostics}
    return {**payload, "truenas": enriched_truenas}


async def prepare_homelab_reconciliation_context(
    services: list[CatalogRoute],
    *,
    timings_ms: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Read independent providers once while service probes are running.

    A caller-owned ``timings_ms`` keeps the provider phases observed so far
    when an outer deadline cancels the reconciliation.
    """
    timings_ms = {} if timings_ms is None else timings_ms
    declared_task = asyncio.create_task(timed_homelab_phase("declared_catalog", fetch_runtime_service_catalog_v2(), timings_ms))
    cloudflare_task = asyncio.create_task(timed_homelab_phase("cloudflare_exposure", observe_cloudflare_exposure(), timings_ms))
    topology_task = asyncio.create_task(timed_homelab_phase("topology", fetch_homelab_topology(), timings_ms))
    pfsense_dns_task = asyncio.create_task(
        timed_homelab_phase(
            "pfsense_posture",
            observe_pfsense_dns_posture(
                truenas_hosts=_truenas_internal_hosts(services),
            ),
            timings_ms,
        ),
    )
    tasks = (declared_task, cloudflare_task, topology_task, pfsense_dns_task)
    try:
        declared, cloudflare, topology, pfsense_dns = await asyncio.gather(*tasks)
    finally:
        await cancel_unfinished_tasks(*tasks)
    return {
        "services": services,
        "declared": declared,
        "cloudflare": cloudflare,
        "topology": topology,
        "pfsense_dns": pfsense_dns,
        "performance_phases_ms": timings_ms,
    }


_RUNTIME_OK_STATES = frozenset({"ACTIVE", "HEALTHY", "RUNNING", "STARTED", "UP"})
_RUNTIME_FAIL_STATES = frozenset({"CRASHED", "DOWN", "ERROR", "FAILED", "STOPPED", "STOPPING"})


def _runtime_health_state(value: str | None) -> str:
    state = str(value or "").strip().upper()
    if state in _RUNTIME_OK_STATES:
        return "ok"
    if state in _RUNTIME_FAIL_STATES:
        return "fail"
    return "warn" if state else "unknown"


def _topology_runtime_match(
    runtime: TrueNASRuntimeSnapshot,
    *,
    app_id: str | None,
    container_service: str | None,
) -> tuple[ObservedApp, ObservedContainer | None] | None:
    matches: list[tuple[ObservedApp, ObservedContainer | None]] = []
    for app in runtime.apps:
        identity = {app.app_id.strip().casefold(), app.name.strip().casefold()}
        if app_id and app_id.strip().casefold() not in identity:
            continue
        if container_service:
            wanted = container_service.strip().casefold()
            containers = [container for container in app.containers if str(container.service_name or "").strip().casefold() == wanted]
            if containers:
                matches.append((app, containers[0]))
                continue
            if not app_id and wanted in identity:
                matches.append((app, None))
                continue
            if app_id and not app.containers:
                matches.append((app, None))
                continue
            continue
        if app_id:
            matches.append((app, None))
    return matches[0] if len(matches) == 1 else None


def _runtime_row(
    service_id: str,
    name: str,
    app: ObservedApp,
    container: ObservedContainer | None,
    runtime: TrueNASRuntimeSnapshot,
    *,
    url: str | None,
    job: bool,
    container_service: str | None,
    presentation_role: str,
    flag: str,
) -> dict[str, Any]:
    """Health row backed only by TrueNAS runtime evidence (app or container state)."""
    observed_state = container.state if container is not None else app.state
    local_state = "unknown" if runtime.stale else _runtime_health_state(observed_state)
    # F14: TrueNAS reports a container `exited` only with exit code 0 (non-zero is `crashed`): a finished job.
    job_completed = local_state == "warn" and container is not None and job and str(observed_state).strip().upper() == "EXITED"
    if job_completed:
        local_state = "ok"
    return {
        "id": service_id,
        "name": name,
        "url": url,
        "reachable": local_state == "ok" and not job_completed,
        "http_status": 0,
        "state": local_state,
        "direct_state": None,
        "internal_state": None,
        "runtime_state": str(observed_state or app.state or "UNKNOWN"),
        "runtime_app": app.app_id,
        "runtime_reachable": runtime.reachable,
        "runtime_stale": runtime.stale,
        "observed_at": runtime.observed_at,
        "observation_stale": runtime.stale,
        flag: True,
        "presentation_role": presentation_role,
        "runtime_container_service": (container.service_name if container is not None else container_service),
        # Lets a stale board snapshot keep this row (site_health_v2).
        **observation_clock(runtime.observed_at, stale=runtime.stale),
    }


def _catalog_runtime_candidates(name: str, source_path: str) -> list[tuple[str, str | None]]:
    """(app, container) guesses for a Backstage entity: ``apps/<app>/`` owns its containers."""
    parts = source_path.split("/")
    app = parts[1] if len(parts) > 2 and parts[0] == "apps" else name
    if name == app:
        return [(app, None)]
    suffix = name.removeprefix(app + "-")
    if suffix == name:
        return []
    # Compose service names mix `-` and `_` (e.g. `redis_exporter`).
    return [(app, variant) for variant in dict.fromkeys((suffix, suffix.replace("-", "_")))]


def _append_catalog_runtime_evidence(
    rows: list[dict[str, Any]],
    *,
    catalog: Any,
    runtime: TrueNASRuntimeSnapshot | None,
    job_ids: frozenset[str] = frozenset(),
) -> list[dict[str, Any]]:
    """Give Backstage components absent from the topology a TrueNAS runtime row.

    Sub-containers of an App (``sentry-snuba-replacer``) and Apps missing from the
    topology (``emby``) were never observed, so they stayed UNKNOWN forever.
    Only an unambiguous app/container match produces evidence.
    """
    if runtime is None or not runtime.reachable or catalog is None:
        return rows
    known = {str(row.get("id") or "") for row in rows} | {str(row.get("entity_ref") or "") for row in rows}
    result = list(rows)
    for entity in getattr(catalog, "entities", []):
        name = entity.metadata.name
        if entity.kind not in ("Component", "Resource") or name in known or entity.entityRef in known:
            continue
        for app_id, container_service in _catalog_runtime_candidates(name, entity.sourcePath):
            matched = _topology_runtime_match(runtime, app_id=app_id, container_service=container_service)
            if matched is None or (container_service and matched[1] is None):
                continue
            app, container = matched
            row = _runtime_row(
                name,
                entity.metadata.title or name,
                app,
                container,
                runtime,
                url=None,
                job=name in job_ids or entity.spec.get("type") == "job",
                container_service=container_service,
                presentation_role="support",
                flag="catalog_runtime_projection",
            )
            result.append({**row, "entity_ref": entity.entityRef})
            known.add(name)
            break
    return result


def _mark_inactive_topology_nodes(rows: list[dict[str, Any]], *, topology: Any) -> list[dict[str, Any]]:
    """Planned/disabled nodes without a row are declared not deployed, never probed."""
    known = {str(row.get("id") or "") for row in rows}
    inactive = [
        {"id": node.id, "name": node.name, "state": "unknown", "lifecycle": node.status, "not_deployed": True}
        for node in getattr(topology, "nodes", [])
        if node.status in {"planned", "disabled"} and node.id not in known
    ]
    return [*rows, *inactive]


def _append_runtime_topology_component_evidence(
    rows: list[dict[str, Any]],
    *,
    topology: Any,
    runtime: TrueNASRuntimeSnapshot | None,
    job_ids: frozenset[str] = frozenset(),
) -> list[dict[str, Any]]:
    """Project observed runtime-backed topology nodes missing from the legacy service list."""
    if runtime is None or not runtime.reachable:
        return rows

    result = [dict(row) for row in rows]
    known_ids = {str(row.get("id") or "") for row in result if row.get("id")}
    for node in topology.nodes:
        if node.id in known_ids or node.status in {"planned", "disabled"}:
            continue
        binding = node.runtime
        if binding is None or binding.provider != "truenas-app":
            continue
        matched = _topology_runtime_match(
            runtime,
            app_id=binding.app_id,
            container_service=binding.container_service,
        )
        if matched is None:
            continue
        app, container = matched
        result.append(
            _runtime_row(
                node.id,
                node.name,
                app,
                container,
                runtime,
                url=node.url or node.internal_url,
                job=node.id in job_ids,
                container_service=binding.container_service,
                presentation_role=node.presentation_role or "support",
                flag="topology_runtime_projection",
            ),
        )
        known_ids.add(node.id)
    return result


def _reconcile_shared_component_evidence(
    rows: list[dict[str, Any]],
    shared_checks: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Fold stronger application probes into service state before dependency propagation."""
    if not isinstance(shared_checks, dict):
        return rows

    by_id = {str(row.get("id")): row for row in rows if isinstance(row, dict) and row.get("id")}
    mappings = {
        "postgres": ("postgresql", "sql_query"),
    }
    for check_key, (service_id, evidence_kind) in mappings.items():
        check = shared_checks.get(check_key)
        row = by_id.get(service_id)
        if not isinstance(check, dict) or row is None or check.get("skipped") is True:
            continue
        reachable = check.get("reachable")
        if not isinstance(reachable, bool):
            continue

        previous_state = str(row.get("state") or "unknown").lower()
        row["component_probe_key"] = check_key
        row["component_probe_kind"] = evidence_kind
        row["component_reachable"] = reachable
        if reachable:
            row["state"] = "ok"
            if previous_state != "ok":
                row["evidence_conflict"] = True
                row["reconciliation_note"] = f"{check_key} application probe succeeded while homelab evidence reported {previous_state}; application evidence wins"
        elif previous_state == "ok":
            row["state"] = "warn"
            row["evidence_conflict"] = True
            row["reconciliation_note"] = f"{check_key} application probe failed while alternate homelab evidence reports operational"
        elif previous_state == "unknown":
            row["state"] = "warn"
    return rows


def _declared_job_ids(services: Any, catalog: Any | None) -> frozenset[str]:
    """One-shot services of the topology (kind) or of Backstage (type): exited with code 0 is a success."""
    declared = {service.service_id for service in services if service.kind == "job"}
    typed = {entity.metadata.name for entity in getattr(catalog, "entities", ()) if entity.spec.get("type") == "job"}
    return frozenset(declared | typed)


async def _optional_catalog() -> Any | None:
    """Backstage v2 catalog for runtime projection; its absence only skips that step."""
    from nabla.api.site_architecture_catalog import SiteCatalogV2Unavailable, fetch_site_catalog_v2  # noqa: PLC0415

    try:
        return await asyncio.wait_for(fetch_site_catalog_v2(), timeout=2.0)
    except (SiteCatalogV2Unavailable, TimeoutError, OSError, ValueError):
        return None


async def _optional_catalog_source() -> dict[str, Any] | None:
    """Raw verified catalog (annotations included), else the packaged snapshot."""
    from nabla.api.site_architecture_catalog import (  # noqa: PLC0415
        SiteCatalogV2Unavailable,
        fetch_catalog_v2_source,
        load_catalog_snapshot,
    )

    try:
        return await asyncio.wait_for(fetch_catalog_v2_source(), timeout=2.0)
    except (SiteCatalogV2Unavailable, TimeoutError, OSError, ValueError):
        try:
            return load_catalog_snapshot()
        except (OSError, ValueError):
            return None


async def _append_status_source_evidence(
    rows: list[dict[str, Any]],
    *,
    runtime: TrueNASRuntimeSnapshot | None,
) -> list[dict[str, Any]]:
    """Catalog lifecycle and ``albandrieu.com/status-source``: Prometheus (``up``, CrowdSec LAPI pulls) and TrueNAS runtime."""
    raw_catalog = await _optional_catalog_source()
    rows = apply_catalog_lifecycle(rows, raw_catalog)
    sources = status_sources(raw_catalog)
    if not sources:
        return rows
    values = await prometheus_values(sources)
    return apply_status_sources(rows, sources, values=values, runtime=runtime)


async def reconcile_homelab_health_payload(
    payload: dict[str, Any],
    *,
    context: dict[str, Any] | None = None,
    shared_checks: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Reconcile probes without repeating TrueNAS/Cloudflare/pfSense reads."""
    reconciliation_started = time.perf_counter()
    if context is None:
        services = await fetch_catalog_routes()
        context = await prepare_homelab_reconciliation_context(services)
    else:
        services = context["services"]

    timings_ms = dict(context.get("performance_phases_ms") or {})
    declared = context["declared"]
    cloudflare = context["cloudflare"]
    topology = context["topology"]
    pfsense_dns = context["pfsense_dns"]
    cloudflare_summary = cloudflare.summary()
    payload = _enrich_truenas_flow(
        payload,
        pfsense_dns=pfsense_dns,
        cloudflare=cloudflare_summary,
    )

    checked_at = str(payload.get("checked_at") or "").strip() or None
    truenas = payload.get("truenas")
    api_result = truenas.get("api") if isinstance(truenas, dict) else None
    runtime_started = time.perf_counter()
    runtime = runtime_snapshot_from_health_api(
        api_result if isinstance(api_result, dict) else None,
        observed_at=checked_at,
    )
    runtime_source = "health_api"
    if runtime is None:
        runtime = await fetch_truenas_runtime()
        runtime_source = "runtime_fallback"
    record_homelab_phase(
        timings_ms,
        "truenas_runtime",
        time.perf_counter() - runtime_started,
    )

    runtime_bindings = {service.service_id: service.runtime for service in declared.services if service.runtime is not None}
    public_results = [dict(row) for row in payload.get("services", []) if isinstance(row, dict)]
    internal_results = [dict(row) for row in payload.get("internal_services", []) if isinstance(row, dict)]
    reconciled = build_reconciled_service_health(
        services,
        public_results=public_results,
        internal_results=internal_results,
        runtime=runtime,
        tunnels=cloudflare.tunnels,
        runtime_bindings=runtime_bindings,
        cloudflare_stale=cloudflare.stale,
        cloudflare_status_confirmed=cloudflare_summary.get("status_confirmed"),
        cloudflare_warning=cloudflare_summary.get("warning"),
        checked_at=checked_at,
        internal_probes_enabled=(payload.get("internal_probes_enabled") if isinstance(payload.get("internal_probes_enabled"), bool) else None),
    )
    catalog = await _optional_catalog()
    job_ids = _declared_job_ids(declared.services, catalog)
    reconciled = _append_runtime_topology_component_evidence(
        reconciled,
        topology=topology,
        runtime=runtime,
        job_ids=job_ids,
    )
    reconciled = _append_catalog_runtime_evidence(
        reconciled,
        catalog=catalog,
        runtime=runtime,
        job_ids=job_ids,
    )
    reconciled = await _append_status_source_evidence(reconciled, runtime=runtime)
    reconciled = _mark_inactive_topology_nodes(reconciled, topology=topology)
    reconciled = _reconcile_shared_component_evidence(reconciled, shared_checks)
    now = datetime.now(timezone.utc)
    # F13 (16/11): mark night and planned Apps before propagating, so their dependents
    # see an unknown dependency, never a failure; mark again below to restore the label.
    reconciled = mark_not_deployed(mark_scheduled_off_window(reconciled, services, now), services)
    dependency_aware = propagate_required_dependency_health(reconciled, topology)
    exposure_aware = enrich_service_exposure(
        dependency_aware,
        services,
        cloudflare,
    )
    record_homelab_phase(
        timings_ms,
        "reconciliation",
        time.perf_counter() - reconciliation_started,
    )
    performance_phases = {phase: timings_ms.get(phase) for phase in HOMELAB_HEALTH_PERF_PHASES if phase != "total"}
    return {
        **payload,
        "schema_version": 6,
        "telemetry_catalogue": telemetry_catalogue(topology),
        "performance": {
            "phases_ms": performance_phases,
            "fixed_cardinality": True,
            "phase_count": len(HOMELAB_HEALTH_PERF_PHASES),
        },
        "services": mark_not_deployed(mark_scheduled_off_window(exposure_aware, services, now), services),
        "truenas_runtime_reachable": runtime.reachable,
        "truenas_runtime_stale": runtime.stale,
        "truenas_runtime_error": runtime.error,
        "cloudflare_configured": cloudflare.configured,
        "cloudflare_tunnels_observed": len(cloudflare.tunnels),
        "cloudflare": cloudflare_summary,
        "pfsense": {"dns": pfsense_dns},
        "reconciliation": {
            "provider_reads_reused": True,
            "truenas_runtime_source": runtime_source,
            "evidence_priority": [
                "truenas_runtime",
                "http_https_tcp",
                "required_dependencies",
                "pfsense",
                "cloudflare",
                "prometheus",
            ],
        },
    }


__all__ = [
    "build_reconciled_service_health",
    "prepare_homelab_reconciliation_context",
    "reconcile_homelab_health_payload",
]
