# ruff: noqa: PLC0415, PLW0603 -- probes stay lazy and cache state is process-local.
"""Single-flight, stale-while-revalidate snapshot for the public health board."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from copy import deepcopy
import logging
import math
import time
from typing import Any

from fastapi import Request

from nabla.api.health_board_diagnostics import (
    build_extended_healthz as _build_extended_healthz,
    build_runtime_snapshot,
    build_sickz_snapshot as _build_sickz_snapshot,
    cloudflare_unconfirmed_check,
)
from nabla.api.health_board_enrichment import (
    annotate_pfsense_ingress_policy as _annotate_pfsense_ingress_policy,
    annotate_talos_vm_health as _annotate_talos_vm_health,
    annotate_truenas_ingress_policy as _annotate_truenas_ingress_policy,
)
from nabla.api.health_probe_utils import cancel_unfinished_tasks
from nabla.api.platform_health_diagnostics import (
    short_error as _short_error,
    utc_now as _utc_now,
)
from nabla.api.synthetic_probe_comparison import (
    compare_internal_probe_evidence,
    evaluate_internal_probe_delegation,
    gatus_evidence_by_entity,
)
from nabla.settings.health_runtime import HealthRuntimeSettings
from nabla.api.runtime_environment import fastapi_cloud_runtime_detected

_cloudflare_unconfirmed_check = cloudflare_unconfirmed_check

logger = logging.getLogger(__name__)

_HEALTHZ_OPTIONAL_ENRICHMENT_DEADLINE_SEC = 5.0
_SICKZ_POLICY_DEADLINE_SEC = 6.0
_HOMELAB_SNAPSHOT_DEADLINE_SEC = 12.0
_HEALTH_BOARD_REFRESH_DEADLINE_SEC = 40.0
_HOMELAB_DEADLINE_ERROR = "aggregate homelab diagnostic deadline exceeded"
# Fixed vocabulary for the await an aggregate homelab snapshot is blocked on.
_HOMELAB_SNAPSHOT_STAGES = frozenset(
    {
        "catalog",
        "component_checks",
        "probes",
        "reconciliation_context",
        "reconciliation",
        "complete",
    },
)
# Provider phases read by prepare_homelab_reconciliation_context().
_HOMELAB_CONTEXT_PHASES = (
    "declared_catalog",
    "cloudflare_exposure",
    "topology",
    "pfsense_posture",
)
_cache_lock = asyncio.Lock()
_cached_snapshot: dict[str, Any] | None = None
_cached_public_projection: tuple[dict[str, Any], list[dict[str, Any]]] | None = None
_cached_at = 0.0
_refresh_task: asyncio.Task[None] | None = None
_last_refresh_error: str | None = None
_last_refresh_attempt_at = 0.0
_next_refresh_allowed_at = 0.0
_CLOUD_MIN_REFRESH_INTERVAL_SECONDS = 30.0
# Passive public reads accept a Cloud snapshot up to this age (PR #405).
_CLOUD_CACHE_MIN_TTL_SECONDS = 180.0


def _cloud_budget_enabled() -> bool:
    """Only apply stricter budgets to FastAPI Cloud, never the trusted LAN."""
    from os import environ

    return fastapi_cloud_runtime_detected(environ.get("APP_DOMAIN"))


def _ttl_seconds() -> float:
    """Use a longer bounded health snapshot TTL on resource-limited Cloud."""
    config = HealthRuntimeSettings()
    return config.cloud_health_board_cache_ttl_seconds if _cloud_budget_enabled() else config.health_board_cache_ttl_seconds


def _failure_backoff_seconds() -> float:
    return HealthRuntimeSettings().cloud_health_board_failure_backoff_seconds if _cloud_budget_enabled() else 0.0


async def build_extended_healthz(
    request: Request,
    *,
    reconciliation_context: Awaitable[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return await _build_extended_healthz(
        request,
        reconciliation_context=reconciliation_context,
        deadline_seconds=_HEALTHZ_OPTIONAL_ENRICHMENT_DEADLINE_SEC,
    )


def _enter_stage(progress: dict[str, Any], stage: str) -> None:
    """Record the await in progress so a deadline can name where it blocked."""
    now = time.perf_counter()
    previous = progress.get("stage")
    if isinstance(previous, str):
        stages_ms = progress.setdefault("stages_ms", {})
        elapsed = now - progress.get("stage_started", now)
        stages_ms[previous] = round(elapsed * 1000, 1)
    progress["stage"] = stage
    progress["stage_started"] = now


async def _build_homelab_snapshot(
    shared_checks: dict[str, Any] | None = None,
    *,
    catalog_services: list[Any] | None = None,
    reconciliation_context: Awaitable[dict[str, Any]] | dict[str, Any] | None = None,
    homelab_payload: Awaitable[dict[str, Any]] | None = None,
    progress: dict[str, Any] | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    progress = {} if progress is None else progress
    from nabla.api.component_health import (
        build_component_checks,
        component_status,
        pfsense_unbound_component,
        truenas_component,
    )
    from nabla.api.db.database import engine
    from nabla.api.demo.socket.redis import redis
    from nabla.api.catalog_routes import fetch_catalog_routes
    from nabla.api.homelab_health import build_homelab_health_payload
    from nabla.api.homelab_health_evidence import (
        prepare_homelab_reconciliation_context,
        reconcile_homelab_health_payload,
    )
    from nabla.api.homelab_performance import finalize_homelab_performance
    from nabla.api.provider_credentials import infrastructure_provider_credentials

    _enter_stage(progress, "catalog")
    services = list(catalog_services) if catalog_services is not None else await fetch_catalog_routes()
    owned_tasks: list[asyncio.Future[Any]] = []
    probe_task = asyncio.ensure_future(
        homelab_payload if homelab_payload is not None else build_homelab_health_payload(catalog_services=services),
    )
    if probe_task is not homelab_payload:
        owned_tasks.append(probe_task)
    progress["probe_task"] = probe_task
    try:
        if reconciliation_context is None:
            phases_ms = progress.setdefault("provider_phases_ms", {})
            context_task = asyncio.create_task(prepare_homelab_reconciliation_context(services, timings_ms=phases_ms))
            owned_tasks.append(context_task)
            context_awaitable: Awaitable[dict[str, Any]] | dict[str, Any] = context_task
        else:
            context_awaitable = reconciliation_context
        if shared_checks is None:
            _enter_stage(progress, "component_checks")
            components = await build_component_checks(
                redis_client=redis,
                engine=engine,
                homelab_snapshot=probe_task,
            )
            _enter_stage(progress, "probes")
            homelab = await probe_task
        else:
            _enter_stage(progress, "probes")
            homelab = await probe_task
            components = {key: shared_checks.get(key, {"reachable": None, "skipped": True}) for key in ("postgres", "redis", "supabase", "cloudflare", "freebox", "pfsense")}
            components["truenas"] = truenas_component(homelab)
        _enter_stage(progress, "reconciliation_context")
        reconciliation_context_value = context_awaitable if isinstance(context_awaitable, dict) else await context_awaitable
        _enter_stage(progress, "reconciliation")
        payload = await reconcile_homelab_health_payload(
            homelab,
            context=reconciliation_context_value,
            shared_checks=components,
        )
    finally:
        await cancel_unfinished_tasks(*owned_tasks)
    _enter_stage(progress, "complete")
    from nabla.api.edge_provider import pfsense_retired

    components["unbound"] = (
        {
            "reachable": None,
            "state": "unknown",
            "skipped": True,
            "critical": False,
            "reason": "pfSense Unbound retired; monitor the current LAN DNS separately",
        }
        if pfsense_retired()
        else pfsense_unbound_component(payload)
    )
    payload["components_status"] = component_status(components)
    payload["components"] = components
    payload["provider_credentials"] = infrastructure_provider_credentials()
    return finalize_homelab_performance(
        payload,
        total_seconds=time.perf_counter() - started,
    )


def _planned_truenas_timeout_stages(path_mode: str, error: str) -> list[dict[str, Any]]:
    """Preserve the expected request path even when aggregate evidence is lost."""
    detail = f"Not measured: {error}"
    route_label = "Direct LAN route" if path_mode == "direct_lan" else "HAProxy public route"
    stages = [
        {"id": "dns", "label": "DNS resolution", "state": "blocked", "detail": detail},
        {"id": "socket", "label": "TCP :7000", "state": "blocked", "detail": detail},
        {"id": "tls", "label": "TLS handshake", "state": "blocked", "detail": detail},
    ]
    if path_mode != "direct_lan":
        stages.extend(
            [
                {"id": "wan_socket", "label": "WAN TCP :7000", "state": "blocked", "detail": detail},
                {"id": "wan_tls", "label": "WAN TLS + SNI", "state": "blocked", "detail": detail},
                {
                    "id": "wan_path_comparison",
                    "label": "Hostname ↔ WAN :7000",
                    "state": "blocked",
                    "detail": detail,
                },
            ],
        )
    stages.extend(
        [
            {
                "id": "route",
                "label": route_label,
                "state": "blocked",
                "detail": detail,
            },
            {
                "id": "https",
                "label": "TrueNAS HTTPS listener",
                "state": "blocked",
                "detail": detail,
            },
            {
                "id": "websocket",
                "label": "WebSocket /api/current",
                "state": "blocked",
                "detail": detail,
            },
            {
                "id": "authentication",
                "label": "TrueNAS API authentication",
                "state": "blocked",
                "detail": detail,
            },
            {
                "id": "api",
                "label": "TrueNAS API · system.version + app.query",
                "state": "blocked",
                "detail": detail,
            },
        ],
    )
    return stages


def _completed_probe_payload(task: object) -> dict[str, Any] | None:
    """Return the raw probe matrix only if it finished before the deadline."""
    if not isinstance(task, asyncio.Future) or not task.done() or task.cancelled():
        return None
    if task.exception() is not None:
        return None
    result = task.result()
    return deepcopy(result) if isinstance(result, dict) else None


def _homelab_deadline_payload(
    progress: dict[str, Any],
    *,
    elapsed_seconds: float,
) -> dict[str, Any]:
    """Keep evidence gathered before the aggregate deadline instead of erasing it."""
    from nabla.api.homelab_health import internal_probes_enabled
    from nabla.api.homelab_performance import finalize_homelab_performance
    from nabla.api.provider_credentials import infrastructure_provider_credentials
    from nabla.api.runtime_environment import homelab_runtime_detected

    error = _HOMELAB_DEADLINE_ERROR
    probes = _completed_probe_payload(progress.get("probe_task"))
    if probes is None:
        path_mode = "direct_lan" if homelab_runtime_detected() else "public_wan_haproxy"
        lan_probes_enabled = internal_probes_enabled()
        evidence: dict[str, Any] = {
            "truenas": {
                "id": "truenas",
                "state": "warn",
                "diagnostics": {
                    "stages": _planned_truenas_timeout_stages(path_mode, error),
                    "unavailable": True,
                    "error_kind": "deadline",
                    "detail": error,
                    "path_mode": path_mode,
                },
            },
            "services": [],
            "internal_probes_enabled": lan_probes_enabled,
            "internal_services": [],
            "probe_summary": {
                "public": {},
                "internal": {"enabled": lan_probes_enabled},
            },
        }
    else:
        # Raw probes are real measurements; only the reconciliation is missing.
        evidence = probes

    stage = progress.get("stage")
    raw_phases = progress.get("provider_phases_ms")
    tracked = isinstance(raw_phases, dict)
    phases_ms = dict(raw_phases or {}) if tracked else {}
    unfinished = [phase for phase in _HOMELAB_CONTEXT_PHASES if phase not in phases_ms] if tracked else []
    payload = finalize_homelab_performance(
        {"performance": {"phases_ms": phases_ms}},
        total_seconds=elapsed_seconds,
    )
    return {
        **evidence,
        "schema_version": 2,
        "status": "degraded",
        "timed_out": True,
        "error": error,
        "error_kind": "deadline",
        "evidence_scope": "raw_probes" if probes is not None else "none",
        "reconciled": False,
        "deadline": {
            "budget_seconds": _HOMELAB_SNAPSHOT_DEADLINE_SEC,
            "blocked_stage": stage if stage in _HOMELAB_SNAPSHOT_STAGES else None,
            "stages_ms": dict(progress.get("stages_ms") or {}),
            "provider_phases_tracked": tracked,
            "unfinished_provider_phases": unfinished,
        },
        "performance": payload["performance"],
        "components_status": "degraded",
        "components": {},
        "provider_credentials": infrastructure_provider_credentials(),
    }


async def build_homelab_snapshot(
    shared_checks: dict[str, Any] | None = None,
    *,
    catalog_services: list[Any] | None = None,
    reconciliation_context: Awaitable[dict[str, Any]] | dict[str, Any] | None = None,
    homelab_payload: Awaitable[dict[str, Any]] | None = None,
    provider_phases_ms: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Build homelab diagnostics without allowing a provider hang to hold the route.

    ``provider_phases_ms`` is the timing dict shared with an externally created
    reconciliation context, so a deadline can still attribute the slow provider.
    """
    started = time.perf_counter()
    progress: dict[str, Any] = {}
    if provider_phases_ms is not None:
        progress["provider_phases_ms"] = provider_phases_ms
    try:
        async with asyncio.timeout(_HOMELAB_SNAPSHOT_DEADLINE_SEC):
            payload = await _build_homelab_snapshot(
                shared_checks,
                catalog_services=catalog_services,
                reconciliation_context=reconciliation_context,
                homelab_payload=homelab_payload,
                progress=progress,
            )
        return {
            **payload,
            "status": payload.get("components_status", "healthy"),
            "timed_out": False,
            "error": None,
        }
    except TimeoutError:
        elapsed = time.perf_counter() - started
        logger.warning(
            "homelab snapshot deadline exceeded deadline_seconds=%.1f elapsed_seconds=%.3f blocked_stage=%s",
            _HOMELAB_SNAPSHOT_DEADLINE_SEC,
            elapsed,
            progress.get("stage"),
        )
        return _homelab_deadline_payload(progress, elapsed_seconds=elapsed)


async def build_sickz_snapshot(request: Request) -> dict[str, Any]:
    return await _build_sickz_snapshot(
        request,
        deadline_seconds=_SICKZ_POLICY_DEADLINE_SEC,
    )


async def build_health_board_snapshot(request: Request) -> dict[str, Any]:
    """Reuse one provider context while keeping standalone health endpoints independent."""
    from nabla.api.catalog_routes import fetch_catalog_routes
    from nabla.api.homelab_health import build_homelab_health_payload
    from nabla.api.homelab_health_evidence import prepare_homelab_reconciliation_context
    from nabla.api.platform_metrics import fetch_platform_metrics
    from nabla.api.connection_matrix import build_connection_matrix
    from nabla.api.external_connection_probes import fetch_external_connection_probes

    services = await fetch_catalog_routes()
    provider_phases_ms: dict[str, float] = {}
    reconciliation_task = asyncio.create_task(
        prepare_homelab_reconciliation_context(services, timings_ms=provider_phases_ms),
    )
    homelab_payload_task = asyncio.create_task(
        build_homelab_health_payload(catalog_services=services),
    )
    healthz_task = asyncio.create_task(
        build_extended_healthz(
            request,
            reconciliation_context=reconciliation_task,
        ),
    )
    runtime_task = asyncio.create_task(build_runtime_snapshot(request))
    try:
        healthz, runtime = await asyncio.gather(healthz_task, runtime_task)
        healthz = _annotate_pfsense_ingress_policy(healthz, runtime)
        homelab = await build_homelab_snapshot(
            healthz.get("checks"),
            catalog_services=services,
            reconciliation_context=reconciliation_task,
            homelab_payload=homelab_payload_task,
            provider_phases_ms=provider_phases_ms,
        )
        homelab = _annotate_truenas_ingress_policy(homelab, runtime)
        healthz = _annotate_talos_vm_health(healthz, homelab)
    finally:
        await cancel_unfinished_tasks(reconciliation_task, homelab_payload_task, healthz_task, runtime_task)

    metrics_task = asyncio.create_task(fetch_platform_metrics())
    connections_task = asyncio.create_task(fetch_external_connection_probes())
    try:
        platform_metrics, external_connections = await asyncio.gather(metrics_task, connections_task)
    finally:
        await cancel_unfinished_tasks(metrics_task, connections_task)
    # Derive separate connection-layer evidence without a second provider
    # query or trusting a green scrape as application health.
    homelab = {
        **homelab,
        "connection_matrix": build_connection_matrix(
            homelab,
            platform_metrics,
            external_connections,
        ),
    }
    internal_probe_comparison = compare_internal_probe_evidence(
        homelab,
        platform_metrics,
    )
    internal_probe_delegation = evaluate_internal_probe_delegation(
        platform_metrics,
        internal_probe_comparison,
    )
    sickz = await build_sickz_snapshot(request)
    revisions = {route.catalog_revision for route in services}
    return {
        "schema_version": 1,
        "catalog_revision": next(iter(revisions)) if len(revisions) == 1 else None,
        "generated_at": _utc_now(),
        "runtime": runtime,
        "healthz": healthz,
        "homelab": homelab,
        "platform_metrics": platform_metrics,
        "internal_probe_comparison": internal_probe_comparison,
        "internal_probe_delegation": internal_probe_delegation,
        "gatus_evidence": gatus_evidence_by_entity(homelab, platform_metrics),
        "sickz": sickz,
    }


async def _refresh(request: Request) -> None:
    global _cached_at, _cached_snapshot, _cached_public_projection, _last_refresh_error, _next_refresh_allowed_at
    started = time.monotonic()
    try:
        async with asyncio.timeout(_HEALTH_BOARD_REFRESH_DEADLINE_SEC):
            snapshot = await build_health_board_snapshot(request)
    except TimeoutError:
        _last_refresh_error = "health board refresh deadline exceeded"
        _next_refresh_allowed_at = time.monotonic() + _failure_backoff_seconds()
        logger.warning(
            "health board snapshot refresh timed out duration_seconds=%.3f deadline_seconds=%.1f",
            time.monotonic() - started,
            _HEALTH_BOARD_REFRESH_DEADLINE_SEC,
        )
        return
    except Exception as exc:
        _last_refresh_error = _short_error(exc)
        _next_refresh_allowed_at = time.monotonic() + _failure_backoff_seconds()
        logger.warning(
            "health board snapshot refresh failed duration_seconds=%.3f error=%s",
            time.monotonic() - started,
            _last_refresh_error,
        )
        return

    async with _cache_lock:
        _cached_snapshot = snapshot
        _cached_public_projection = None
        _cached_at = time.monotonic()
        _last_refresh_error = None
        _next_refresh_allowed_at = 0.0
    # Optional OWNER-only retained evidence is deliberately independent of
    # the in-memory snapshot. It is sanitized and never stored in a browser.
    from nabla.api.health_board_owner_history import write_owner_last_known

    await write_owner_last_known(snapshot)
    # The board is already published; optional TrueNAS-only alert transport
    # cannot delay or degrade a public health response. Failed transports never
    # alter probe evidence or health states.
    try:
        from nabla.api.apprise_notifications import notify_snapshot

        await notify_snapshot(snapshot)
    except Exception:
        logger.warning("apprise notification dispatch failed (snapshot retained)")
    logger.info(
        "health board snapshot refreshed duration_seconds=%.3f",
        time.monotonic() - started,
    )


def _task_is_running() -> bool:
    return _refresh_task is not None and not _refresh_task.done()


async def get_health_board_snapshot(
    request: Request,
    *,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Return a fresh/stale snapshot immediately and refresh it in the background."""
    global _refresh_task, _last_refresh_attempt_at

    async with _cache_lock:
        now = time.monotonic()
        age = now - _cached_at if _cached_snapshot is not None else None
        fresh = age is not None and age < _ttl_seconds()
        cloud_budget = _cloud_budget_enabled()
        minimum_interval_elapsed = not cloud_budget or now - _last_refresh_attempt_at >= _CLOUD_MIN_REFRESH_INTERVAL_SECONDS
        allowed_by_failure_backoff = now >= _next_refresh_allowed_at
        if (force_refresh or not fresh) and not _task_is_running() and minimum_interval_elapsed and allowed_by_failure_backoff:
            _last_refresh_attempt_at = now
            _refresh_task = asyncio.create_task(
                _refresh(request),
                name="health-board-refresh",
            )
        snapshot = _cached_snapshot
        refreshing = _task_is_running()
        error = _last_refresh_error
        next_refresh_allowed_at = _next_refresh_allowed_at
        last_refresh_attempt_at = _last_refresh_attempt_at

    if snapshot is None:
        return {
            "schema_version": 1,
            "state": "pending",
            "refreshing": refreshing,
            "retry_after_seconds": max(
                2,
                round(
                    max(
                        0.0,
                        next_refresh_allowed_at - now,
                        (_CLOUD_MIN_REFRESH_INTERVAL_SECONDS - (now - last_refresh_attempt_at)) if cloud_budget else 0.0,
                    ),
                ),
            ),
            "generated_at": None,
            "error": error,
            "runtime": None,
            "healthz": None,
            "homelab": None,
            "platform_metrics": None,
            "sickz": None,
        }
    return {
        **deepcopy(snapshot),
        "state": "fresh" if fresh and not force_refresh else "stale",
        "refreshing": refreshing,
        "age_seconds": round(age or 0.0, 3),
        "error": error,
    }


async def peek_public_health_board_snapshot(request: Request | None = None) -> dict[str, Any]:
    """Passive, bounded PUBLIC state projection with zero refresh side effects.

    Cloud landing visits must not start the expensive homelab/Cloudflare/
    Prometheus reconciliation task. Read only evidence already in this worker.
    If it is missing or stale, return UNKNOWN-compatible metadata. No raw
    network fields, per-probe payloads, tokens, or nested providers are copied.
    """
    global _cached_public_projection

    async with _cache_lock:
        snapshot = _cached_snapshot
        if snapshot is None:
            return {"state": "pending"}
        age = time.monotonic() - _cached_at
        cloud = request is not None and fastapi_cloud_runtime_detected(request.url.hostname)
        ttl = max(_ttl_seconds(), _CLOUD_CACHE_MIN_TTL_SECONDS) if cloud else _ttl_seconds()
    if _cached_public_projection is None or _cached_public_projection[0] is not snapshot:
        _cached_public_projection = (snapshot, _public_service_rows(snapshot))
    return {
        "state": "fresh" if age < ttl else "stale",
        "age_seconds": round(age, 3),
        "homelab": {"services": [row.copy() for row in _cached_public_projection[1]]},
    }


def _public_service_rows(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    homelab = snapshot.get("homelab")
    rows = homelab.get("services") if isinstance(homelab, dict) else None
    public_rows = []
    if isinstance(rows, list):
        for item in rows[:2000]:
            if not isinstance(item, dict):
                continue
            public_rows.append(
                {
                    key: item[key]
                    for key in (
                        "id",
                        "effective_state",
                        "state",
                        "observation_stale",
                        "probe_stale",
                        "not_deployed",
                        "lifecycle_state",
                        "entity_ref",
                    )
                    if key in item and isinstance(item[key], (str, bool))
                }
                | {
                    # Probe clocks let a stale snapshot expire row by row (site_health_v2).
                    key: item[key]
                    for key in ("probe_age_seconds", "probe_stale_after_seconds")
                    if isinstance(item.get(key), (int, float)) and not isinstance(item[key], bool) and math.isfinite(item[key])
                },
            )
    return public_rows


async def reset_health_board_cache() -> None:
    """Reset module state for deterministic tests."""
    global _cached_at, _cached_snapshot, _cached_public_projection, _last_refresh_error, _refresh_task
    global _last_refresh_attempt_at, _next_refresh_allowed_at
    async with _cache_lock:
        task = _refresh_task
        _refresh_task = None
        _cached_snapshot = None
        _cached_public_projection = None
        _cached_at = 0.0
        _last_refresh_error = None
        _last_refresh_attempt_at = 0.0
        _next_refresh_allowed_at = 0.0
    if task is not None and not task.done():
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
