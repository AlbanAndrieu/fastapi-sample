# ruff: noqa: PLW0603 -- the module owns one lock-protected snapshot cache.

"""Cached health snapshots for external and optional internal homelab probes."""

from __future__ import annotations

import asyncio
from functools import partial
import time
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx

from nabla.api import cloud_external_status_relay, homelab_probe_batch, homelab_probe_runner, truenas_probe_health
from nabla.api.catalog_routes import CatalogRoute, fetch_catalog_routes
from nabla.api.homelab_truenas_probe import probe_truenas
from nabla.api.health_probe_utils import cancel_unfinished_tasks
from nabla.api.homelab_health_cache import copy_homelab_health_payload
from nabla.api.homelab_service_health import NOT_DEPLOYED_LIFECYCLES
from nabla.api.homelab_probe_evidence import (
    evidence_summary,
    merge_probe_evidence,
)
from nabla.api.homelab_probe_evidence_redis import (
    read_public_probe_evidence,
    write_public_probe_evidence,
)
from nabla.api.homelab_probe_policy import (
    HEALTH_CACHE_TTL_SEC as _HEALTH_CACHE_TTL_SEC,
    INTERNAL_PROBE_TIMEOUT_SEC as _INTERNAL_PROBE_TIMEOUT_SEC,
    INTERNAL_PROBE_CONCURRENCY as _INTERNAL_PROBE_CONCURRENCY,
    MAX_INTERNAL_PROBES_PER_REFRESH as _MAX_INTERNAL_PROBES_PER_REFRESH,
    MAX_PROBE_CONCURRENCY as _MAX_PROBE_CONCURRENCY,
    MAX_PUBLIC_PROBES_PER_REFRESH as _MAX_PUBLIC_PROBES_PER_REFRESH,
    PUBLIC_PROBE_TIMEOUT_SEC as _PUBLIC_PROBE_TIMEOUT_SEC,
    SERVICE_FANOUT_BUDGET_SEC as _SERVICE_FANOUT_BUDGET_SEC,
    estimated_full_cycle_seconds as _estimated_full_cycle_seconds,
    estimated_probe_interval_seconds as _estimated_probe_interval_seconds,
    priority_source as _priority_source,
    rotated_priority_ids as _rotated_priority_ids,
    select_probe_subset as _select_probe_subset,
)
from nabla.api.platform_health_diagnostics import utc_now
from nabla.api.sickz_cloudflare_edge import _probe_http_edge_evidence
from nabla.api.runtime_environment import fastapi_cloud_runtime_detected
from nabla.integrations.truenas_client import truenas_host_port
from nabla.utils.environment import env_bool

_PROBE_TIMEOUT_SEC = 5.0
_INTERNAL_PROBE_ENV = "HOMELAB_INTERNAL_PROBES_ENABLED"
_cache_lock = asyncio.Lock()
_cached_at = 0.0
_cached_payload: dict[str, Any] | None = None


classify_public_http_status = homelab_probe_runner.classify_public_http_status


def internal_probes_enabled() -> bool:
    """Never allow a Cloud runtime to perform internal LAN/TCP fan-out.

    An operator setting alone does not grant Cloud a private network vantage;
    the signed TrueNAS relay reports the homelab results instead.
    """
    return env_bool(_INTERNAL_PROBE_ENV) and not fastapi_cloud_runtime_detected()


_PRIVATE_NAMESPACE_SUFFIX = ".int.albandrieu.com"


def public_probe_candidates(services: list[CatalogRoute], *, lan_vantage: bool) -> list[CatalogRoute]:
    """Routes probed outside-in from this runtime.

    F14 (16/11): from the LAN a ``*.int`` name resolves privately by design, so the
    public probe only saw a non-global DNS answer and reported ``warn``. Its WAN
    check belongs to Cloud; the LAN instance probes the backend instead.
    27/11: the TrueNAS API host is pinned to 172.17.0.24 in the homelab container, so
    its public probe reached the self-signed native UI and said ``fail``; the dedicated
    TrueNAS probe already checks its Access ingress with the right TLS policy.
    """
    pinned = None
    if lan_vantage:
        try:
            pinned = truenas_host_port()[0]
        except ValueError:  # A bad TRUENAS_URL must not stop every other probe.
            pinned = None

    def lan_resolved(url: str) -> bool:
        host = urlsplit(url).hostname or ""
        return host.endswith(_PRIVATE_NAMESPACE_SUFFIX) or host == pinned

    return [service for service in services if service.public_https_probe_url is not None and not (lan_vantage and lan_resolved(service.public_https_probe_url))]


_probe_http_endpoint = homelab_probe_runner.probe_http_endpoint


async def _probe_public_service(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    service: CatalogRoute,
) -> dict[str, Any]:
    """Compatibility facade for public HTTP/Cloudflare probing."""
    return await homelab_probe_runner.probe_public_service(
        client,
        semaphore,
        service,
        http_probe=_probe_http_endpoint,
        edge_probe=_probe_http_edge_evidence,
    )


_probe_internal_service = partial(
    homelab_probe_runner.probe_internal_service,
    timeout_seconds=_INTERNAL_PROBE_TIMEOUT_SEC,
)


async def _collect_bounded_probe_batch(
    probes: list[tuple[CatalogRoute, asyncio.Task[dict[str, Any]]]],
    *,
    scope: Literal["public", "internal"],
    enabled: bool = True,
    eligible_count: int | None = None,
    per_probe_timeout_seconds: float = _PROBE_TIMEOUT_SEC,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Compatibility facade preserving the module-level budget test seam."""
    return await homelab_probe_batch.collect_bounded_probe_batch(
        probes,
        scope=scope,
        enabled=enabled,
        eligible_count=eligible_count,
        per_probe_timeout_seconds=per_probe_timeout_seconds,
        fanout_budget_seconds=_SERVICE_FANOUT_BUDGET_SEC,
        max_concurrency=_INTERNAL_PROBE_CONCURRENCY if scope == "internal" else _MAX_PROBE_CONCURRENCY,
    )


_truenas_internal_target = truenas_probe_health.truenas_internal_target
_truenas_state = truenas_probe_health.truenas_state


async def _probe_truenas(
    semaphore: asyncio.Semaphore,
    *,
    internal_enabled: bool,
) -> dict[str, Any]:
    return await probe_truenas(
        semaphore,
        internal_enabled=internal_enabled,
        http_probe=_probe_http_endpoint,
        internal_probe=_probe_internal_service,
    )


_copy_payload = partial(
    copy_homelab_health_payload,
    cache_ttl_seconds=_HEALTH_CACHE_TTL_SEC,
)

_BatchResult = tuple[list[dict[str, Any]], dict[str, Any]]


async def _run_refresh_probes(
    public_services: list[CatalogRoute],
    internal_services: list[CatalogRoute],
    *,
    public_eligible_count: int,
    internal_eligible_count: int,
    internal_enabled: bool,
) -> tuple[_BatchResult, dict[str, Any], _BatchResult]:
    """Run public, TrueNAS and internal probes concurrently under shared bounds."""
    service_semaphore = asyncio.Semaphore(_MAX_PROBE_CONCURRENCY)
    # Internet-facing probes keep the small shared pool; LAN probes get their own.
    internal_semaphore = asyncio.Semaphore(_INTERNAL_PROBE_CONCURRENCY)
    truenas_semaphore = asyncio.Semaphore(2)
    timeout = httpx.Timeout(_PUBLIC_PROBE_TIMEOUT_SEC)
    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        # Observations must originate from this runtime, never an ambient proxy.
        trust_env=False,
    ) as client:
        truenas_task = asyncio.create_task(
            _probe_truenas(
                truenas_semaphore,
                internal_enabled=internal_enabled,
            ),
        )
        internal_probe_tasks = [
            (
                service,
                asyncio.create_task(
                    _probe_internal_service(internal_semaphore, service),
                ),
            )
            for service in internal_services
        ]
        internal_results_task = asyncio.create_task(
            _collect_bounded_probe_batch(
                internal_probe_tasks,
                scope="internal",
                enabled=internal_enabled,
                eligible_count=internal_eligible_count,
                per_probe_timeout_seconds=_INTERNAL_PROBE_TIMEOUT_SEC,
            ),
        )

        public_probe_tasks = [
            (
                service,
                asyncio.create_task(
                    _probe_public_service(client, service_semaphore, service),
                ),
            )
            for service in public_services
        ]
        public_results_task = asyncio.create_task(
            _collect_bounded_probe_batch(
                public_probe_tasks,
                scope="public",
                eligible_count=public_eligible_count,
                per_probe_timeout_seconds=_PUBLIC_PROBE_TIMEOUT_SEC,
            ),
        )
        coordinators = (public_results_task, truenas_task, internal_results_task)
        try:
            public_batch, truenas, internal_batch = await asyncio.gather(*coordinators)
        finally:
            # Batch coordinators waiting in asyncio.wait don't own cancellation
            # of the individual probes. Drain them before closing the session.
            await cancel_unfinished_tasks(
                *coordinators,
                *(task for _, task in public_probe_tasks),
                *(task for _, task in internal_probe_tasks),
            )
    return public_batch, truenas, internal_batch


def _finalize_scope(
    scope: Literal["public", "internal"],
    results: list[dict[str, Any]],
    summary: dict[str, Any],
    *,
    candidates: list[CatalogRoute],
    limit: int,
    enabled: bool,
    checked_at: str,
    shared_entries: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Merge retained evidence and attach sampling metadata to one probe scope."""
    merged = (
        merge_probe_evidence(
            scope,
            current_results=results,
            eligible_services=candidates,
            checked_at=checked_at,
            shared_entries=shared_entries,
        )
        if enabled
        else []
    )
    # Même règle que mark_not_deployed (nabla-compose#700) : planned/disabled en échec = attendu.
    # Déclaré ≠ observé : l'état observé de la sonde reste intact, seul le classement s'ajoute.
    lifecycles = {service.service_id: service.lifecycle for service in candidates if service.lifecycle in NOT_DEPLOYED_LIFECYCLES}
    merged = [{**row, "lifecycle": lifecycles[row["id"]], "not_deployed": row.get("state") != "ok"} if row.get("id") in lifecycles else row for row in merged]
    summary["evidence"] = evidence_summary(merged, eligible_count=len(candidates))
    summary["priority_source"] = _priority_source(candidates)
    summary["rotated_priority_ids"] = _rotated_priority_ids(candidates, limit=limit) if enabled else []
    summary["estimated_full_cycle_seconds"] = _estimated_full_cycle_seconds(candidates, limit=limit) if enabled else None
    # Include eligible services missing any non-stale origin/retained evidence.
    # Names and canonical IDs only: never expose LAN hosts or token material.
    known_ids = {row.get("id") for row in merged if row.get("probe_source") in {"origin", "memory"} and row.get("probe_stale") is not True}
    summary["unobserved_slots"] = (
        [
            {
                "id": service.service_id,
                "name": service.name,
                # Public URL is safe to disclose; private host/port are intentionally
                # kept out of unobserved slots on potentially public dashboards.
                **({"url": service.public_https_probe_url} if scope == "public" and service.public_https_probe_url else {}),
                "probe_interval_seconds": _estimated_probe_interval_seconds(
                    service,
                    eligible_services=candidates,
                    limit=limit,
                ),
            }
            for service in candidates
            if service.service_id not in known_ids
        ]
        if enabled
        else []
    )
    return merged


def _catalog_coverage(
    services: list[CatalogRoute],
    public_candidates: list[CatalogRoute],
    internal_candidates: list[CatalogRoute],
) -> dict[str, int]:
    """Return catalogue coverage, distinct from rotating probe-slot coverage."""
    # Count unique services only; one may contribute public and LAN slots.
    monitored_ids = {service.service_id for service in (*public_candidates, *internal_candidates)}
    catalog_ids = {service.service_id for service in services}
    return {
        "catalog_service_count": len(services),
        "catalog_observable_service_count": len(catalog_ids & monitored_ids),
        "catalog_unconfigured_service_count": len(catalog_ids - monitored_ids),
    }


def _public_card_candidates(services: list[CatalogRoute]) -> list[dict[str, str]]:
    """Return curated public discovery names without private endpoint or probe evidence."""
    # Inventory does not attest that either service is available.
    public_labels = {"gatus": "Gatus", "garage-webui": "Garage Web UI"}
    return [{"id": service.service_id, "name": public_labels[service.service_id]} for service in services if service.service_id in public_labels and service.public]


async def build_homelab_health_payload(
    *,
    catalog_services: list[CatalogRoute] | None = None,
) -> dict[str, Any]:
    """Return bounded, cached homelab probes with explicit sampling metadata."""
    global _cached_at, _cached_payload

    async with _cache_lock:
        now = time.monotonic()
        if _cached_payload is not None and (now - _cached_at) < _HEALTH_CACHE_TTL_SEC:
            return _copy_payload(
                _cached_payload,
                cache_source="memory",
                cache_age_seconds=now - _cached_at,
            )

        refresh_started = time.perf_counter()
        services = list(catalog_services) if catalog_services is not None else await fetch_catalog_routes()
        internal_enabled = internal_probes_enabled()
        public_candidates = public_probe_candidates(services, lan_vantage=internal_enabled)
        internal_candidates = [service for service in services if service.backend_host and service.backend_port is not None]
        public_services = _select_probe_subset(
            public_candidates,
            limit=_MAX_PUBLIC_PROBES_PER_REFRESH,
        )
        internal_services = (
            _select_probe_subset(
                internal_candidates,
                limit=_MAX_INTERNAL_PROBES_PER_REFRESH,
            )
            if internal_enabled
            else []
        )

        (
            (public_results, public_summary),
            truenas,
            (internal_results, internal_summary),
        ) = await _run_refresh_probes(
            public_services,
            internal_services,
            public_eligible_count=len(public_candidates),
            internal_eligible_count=len(internal_candidates),
            internal_enabled=internal_enabled,
        )

        checked_at = utc_now()
        shared_public_entries, shared_read_ok = await read_public_probe_evidence(
            public_candidates,
        )
        public_results = _finalize_scope(
            "public",
            public_results,
            public_summary,
            candidates=public_candidates,
            limit=_MAX_PUBLIC_PROBES_PER_REFRESH,
            enabled=True,
            checked_at=checked_at,
            shared_entries=shared_public_entries,
        )
        await cloud_external_status_relay.capture_shared(public_candidates, public_results, checked_at=checked_at)
        shared_write_ok = await write_public_probe_evidence(
            public_results,
            checked_at,
        )
        public_summary["evidence_storage"] = "redis_shared" if shared_read_ok and shared_write_ok else "process_memory"
        internal_results = _finalize_scope(
            "internal",
            internal_results,
            internal_summary,
            candidates=internal_candidates,
            limit=_MAX_INTERNAL_PROBES_PER_REFRESH,
            enabled=internal_enabled,
            checked_at=checked_at,
        )
        public_cards = _public_card_candidates(services)

        payload: dict[str, Any] = {
            "schema_version": 3,
            "checked_at": checked_at,
            "refresh_elapsed_ms": max(
                0,
                round((time.perf_counter() - refresh_started) * 1000),
            ),
            "truenas": truenas,
            "services": public_results,
            "public_probe_results": public_results,
            "public_card_candidates": public_cards,
            "internal_probes_enabled": internal_enabled,
            "internal_services": internal_results,
            "probe_summary": {
                "public": public_summary,
                "internal": internal_summary,
                **_catalog_coverage(services, public_candidates, internal_candidates),
                "internal_disabled_eligible_slots": (len(internal_candidates) if not internal_enabled else 0),
                "unsampled_current_window": {
                    "public": max(0, len(public_candidates) - len(public_services)),
                    "internal": (max(0, len(internal_candidates) - len(internal_services)) if internal_enabled else 0),
                },
                "sampling": {
                    "strategy": "priority-plus-rotating-window",
                    "cache_ttl_seconds": _HEALTH_CACHE_TTL_SEC,
                },
            },
        }
        _cached_payload = payload
        _cached_at = time.monotonic()
        return _copy_payload(
            payload,
            cache_source="origin",
            cache_age_seconds=0.0,
        )
