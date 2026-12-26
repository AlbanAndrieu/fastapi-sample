"""Short-lived rolling evidence for sampled homelab service probes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import time
from typing import Any, Literal

from nabla.api.catalog_routes import CatalogRoute
from nabla.api.homelab_probe_diagnostics import classify_probe_diagnostic
from nabla.api.homelab_probe_phase_tracker import DEADLINE_PHASES
from nabla.api.homelab_probe_policy import (
    HEALTH_CACHE_TTL_SEC,
    MAX_INTERNAL_PROBES_PER_REFRESH,
    MAX_PUBLIC_PROBES_PER_REFRESH,
    estimated_probe_interval_seconds,
)

Scope = Literal["public", "internal"]
PROBE_EVIDENCE_TTL_SEC = 300.0
MAX_PROBE_EVIDENCE_RETENTION_SEC = 3600.0


@dataclass(slots=True)
class _ProbeEvidence:
    row: dict[str, Any]
    observed_at: str
    recorded_at: float
    interval_seconds: float | None


_evidence: dict[Scope, dict[str, _ProbeEvidence]] = {
    "public": {},
    "internal": {},
}


def _stale_after_seconds(entry: _ProbeEvidence) -> float:
    cadence = entry.interval_seconds or PROBE_EVIDENCE_TTL_SEC
    return max(HEALTH_CACHE_TTL_SEC * 2, cadence * 2)


def _retention_seconds(entry: _ProbeEvidence) -> float:
    cadence = entry.interval_seconds or PROBE_EVIDENCE_TTL_SEC
    return max(PROBE_EVIDENCE_TTL_SEC, min(MAX_PROBE_EVIDENCE_RETENTION_SEC, cadence * 3))


def _annotated(
    entry: _ProbeEvidence,
    *,
    source: Literal["origin", "memory", "deadline"],
    now: float,
    refresh_error: str | None = None,
) -> dict[str, Any]:
    age = max(0.0, now - entry.recorded_at)
    stale_after = _stale_after_seconds(entry)
    stale = age >= stale_after
    row = {
        **entry.row,
        "probe_source": source,
        "probe_observed_at": entry.observed_at,
        "probe_age_seconds": round(age, 3),
        "probe_stale": stale,
        "probe_stale_after_seconds": round(stale_after, 3),
    }
    if entry.interval_seconds is not None:
        row["probe_interval_seconds"] = round(entry.interval_seconds, 3)
        row["next_probe_in_seconds"] = round(max(0.0, entry.interval_seconds - age), 3)
    if refresh_error:
        row["probe_refresh_error"] = refresh_error
    if stale:
        row["last_known_state"] = entry.row.get("state")
        row["last_known_reachable"] = entry.row.get("reachable")
        if "http_status" in entry.row:
            row["last_known_http_status"] = entry.row.get("http_status")
            row["http_status"] = 0
        row["state"] = "warn"
        row["reachable"] = None
        row["warning"] = "⚠️ Last probe evidence is stale; current service reachability is not confirmed."
    row["diagnostic_category"] = classify_probe_diagnostic(row)
    return row


def _cadence_by_service(
    scope: Scope,
    eligible_services: list[CatalogRoute],
) -> dict[str, float | None]:
    limit = MAX_PUBLIC_PROBES_PER_REFRESH if scope == "public" else MAX_INTERNAL_PROBES_PER_REFRESH
    return {
        service.service_id: estimated_probe_interval_seconds(
            service,
            eligible_services=eligible_services,
            limit=limit,
        )
        for service in eligible_services
    }


def _adopt_shared_entries(
    store: dict[str, _ProbeEvidence],
    shared_entries: list[dict[str, Any]],
    eligible_services: list[CatalogRoute],
    cadence_by_id: dict[str, float | None],
    clock: float,
) -> None:
    """Rebase Redis UTC timestamps to this process's monotonic clock (not shareable across workers)."""
    catalog = {service.service_id: service for service in eligible_services}
    epoch_now = time.time()
    for envelope in shared_entries:
        if not isinstance(envelope, dict):
            continue
        service_id = str(envelope.get("service_id") or "")
        service = catalog.get(service_id)
        row = envelope.get("row")
        observed_at = envelope.get("observed_at")
        if service is None or not isinstance(row, dict) or not isinstance(observed_at, str):
            continue
        if row.get("state") not in {"ok", "warn", "fail"}:
            continue
        try:
            observed = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
            if observed.tzinfo is None:
                continue
            age = epoch_now - observed.timestamp()
        except (ValueError, OverflowError):
            continue
        if age < -30 or age >= MAX_PROBE_EVIDENCE_RETENTION_SEC:
            continue
        safe_row = {
            **row,
            "id": service.service_id,
            "name": service.name,
            "url": service.public_https_probe_url,
        }
        entry = _ProbeEvidence(
            row=safe_row,
            observed_at=observed_at,
            recorded_at=clock - max(0.0, age),
            interval_seconds=cadence_by_id.get(service_id),
        )
        if age >= _retention_seconds(entry):
            continue
        previous = store.get(service_id)
        if previous is None or entry.recorded_at > previous.recorded_at:
            store[service_id] = entry


def merge_probe_evidence(
    scope: Scope,
    *,
    current_results: list[dict[str, Any]],
    eligible_services: list[CatalogRoute],
    checked_at: str,
    now: float | None = None,
    shared_entries: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Merge one rotating sample with still-valid observations from prior cycles."""
    clock = time.monotonic() if now is None else now
    store = _evidence[scope]
    eligible_by_id = {service.service_id: service for service in eligible_services}
    cadence_by_id = _cadence_by_service(scope, eligible_services)

    if scope == "public" and shared_entries:
        _adopt_shared_entries(store, shared_entries, eligible_services, cadence_by_id, clock)

    for service_id, entry in list(store.items()):
        entry.interval_seconds = cadence_by_id.get(service_id)
        expired = clock - entry.recorded_at >= _retention_seconds(entry)
        service = eligible_by_id.get(service_id)
        # A retained TCP failure was measured against one specific endpoint.
        # After a migration it must not be attributed to the new backend.
        target_changed = (
            scope == "internal"
            and service is not None
            and (
                ("host" in entry.row and entry.row["host"] != service.backend_host)
                or ("port" in entry.row and entry.row["port"] != service.backend_port)
                or ("api_probe_url" in entry.row and entry.row["api_probe_url"] != service.internal_api_probe_url)
            )
        )
        if service is None or expired or target_changed:
            del store[service_id]

    current_by_id = {str(row.get("id")): row for row in current_results if row.get("id")}
    merged: dict[str, dict[str, Any]] = {}

    for service_id, row in current_by_id.items():
        previous = store.get(service_id)
        if row.get("timed_out") is True:
            if previous is not None:
                retained = _annotated(
                    previous,
                    source="memory",
                    now=clock,
                    refresh_error=str(row.get("error") or "service probe fan-out budget exceeded"),
                )
                # Keep last-known health distinct from the most recent failed
                # attempt. Only publish fixed phase vocabulary and elapsed time.
                if row.get("deadline_phase") in DEADLINE_PHASES:
                    retained["last_probe_attempt_deadline_phase"] = row["deadline_phase"]
                    elapsed = row.get("deadline_phase_elapsed_ms")
                    retained["last_probe_attempt_deadline_phase_elapsed_ms"] = elapsed if type(elapsed) is int and 0 <= elapsed <= 60_000 else None
                merged[service_id] = retained
            else:
                transient = _ProbeEvidence(
                    row=dict(row),
                    observed_at=checked_at,
                    recorded_at=clock,
                    interval_seconds=cadence_by_id.get(service_id),
                )
                merged[service_id] = _annotated(transient, source="deadline", now=clock)
            continue

        entry = _ProbeEvidence(
            row=dict(row),
            observed_at=checked_at,
            recorded_at=clock,
            interval_seconds=cadence_by_id.get(service_id),
        )
        store[service_id] = entry
        merged[service_id] = _annotated(entry, source="origin", now=clock)

    for service_id, entry in store.items():
        if service_id not in merged:
            merged[service_id] = _annotated(entry, source="memory", now=clock)

    return list(merged.values())


def evidence_summary(
    results: list[dict[str, Any]],
    *,
    eligible_count: int,
) -> dict[str, Any]:
    """Describe rolling evidence coverage independently from this cycle's sample."""
    fresh = sum(row.get("probe_source") == "origin" and row.get("probe_stale") is not True for row in results)
    cached = sum(row.get("probe_source") == "memory" and row.get("probe_stale") is not True for row in results)
    stale = sum(row.get("probe_stale") is True for row in results)
    known = fresh + cached
    return {
        "known": known,
        "fresh": fresh,
        "cached": cached,
        "stale": stale,
        "coverage_percent": (round((known / eligible_count) * 100, 1) if eligible_count > 0 else 100.0),
        "evidence_ttl_seconds": PROBE_EVIDENCE_TTL_SEC,
        "evidence_max_retention_seconds": MAX_PROBE_EVIDENCE_RETENTION_SEC,
    }


def reset_probe_evidence() -> None:
    """Clear process-local rolling evidence for deterministic tests."""
    for values in _evidence.values():
        values.clear()
