"""Only SERVICE-allowlisted Backstage v2 health states; never expose raw probes."""

from __future__ import annotations

from collections import Counter
import math
import os
import re
from typing import Any, Literal

from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field

from nabla.api import health_board, public_status_relay
from nabla.api.runtime_environment import fastapi_cloud_runtime_detected
from nabla.api.site_architecture_catalog import (
    SiteArchitectureCatalogV2,
    fetch_site_catalog_v2,
)
from nabla.api.site_health_visibility import entity_row_ids, inactive_entity_refs

# "scheduled": a night-window App outside its window (not an outage).
State = Literal["ok", "warn", "fail", "unknown", "scheduled"]
BoardState = Literal["fresh", "stale", "pending"]
_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class SiteHealthServiceV2(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    entityRef: str = Field(pattern=r"^(component|resource|api):[a-z0-9-]+/[a-z0-9-]+$")
    state: State


class SiteHealthObservationV2(SiteHealthServiceV2):
    source: Literal["fastapi-board", "truenas-relay", "public-http"]
    freshness: Literal["fresh", "stale"]
    ageSeconds: int | None = Field(default=None, ge=0)


class SiteHealthV2(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    schemaVersion: Literal[2] = 2
    model: Literal["backstage-health"] = "backstage-health"
    catalogRevision: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    boardState: BoardState
    services: list[SiteHealthServiceV2] = Field(max_length=2000)
    observations: list[SiteHealthObservationV2] = Field(default_factory=list, max_length=6000)


def _finite_nonnegative_age(value: object) -> float | None:
    """Return a trusted elapsed time or None; missing/invalid is never zero."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        checked = float(value)
    except OverflowError:
        return None
    return checked if math.isfinite(checked) and checked >= 0 else None


def _verified_state(row: object, snapshot_age_seconds: float = 0.0, *, require_age_evidence: bool = False) -> State:
    if not isinstance(row, dict):
        return "unknown"
    if row.get("observation_stale") is True or row.get("probe_stale") is True:
        return "unknown"
    age = row.get("probe_age_seconds")
    limit = row.get("probe_stale_after_seconds")
    # A cached snapshot keeps its original row ages. Advance the evidence
    # clock by the board cache age before deciding whether it is still valid.
    if isinstance(age, (int, float)) and not isinstance(age, bool) and (isinstance(limit, (int, float)) and not isinstance(limit, bool)):
        checked_age = _finite_nonnegative_age(age)
        checked_limit = _finite_nonnegative_age(limit)
        if checked_age is None or checked_limit is None or checked_limit == 0:
            return "unknown"
        if checked_age + snapshot_age_seconds >= checked_limit:
            return "unknown"
    elif require_age_evidence:
        # A stale snapshot can only vouch for rows that carry their own probe clock.
        return "unknown"
    state = row.get("effective_state") or row.get("state")
    return state if state in ("ok", "warn", "fail", "scheduled") else "unknown"


def verified_health_by_service_id(board: object) -> tuple[BoardState, dict[str, State]]:
    """Share the same freshness/ambiguity contract across v2 and public UI.

    Only the exact service ID and four-state result survive. URLs, network
    probes, credentials and security posture never enter this projection.
    """
    if not isinstance(board, dict):
        board = {}
    value = board.get("state")
    board_state: BoardState = value if value in ("fresh", "stale") else "pending"
    homelab = board.get("homelab")
    rows = homelab.get("services") if isinstance(homelab, dict) else None
    rows = rows if isinstance(rows, list) else []
    if board_state == "pending":
        return board_state, {}
    # A stale snapshot (expired cache TTL, refresh pending) keeps each row only
    # while its own probe is younger than its stale-after limit, advanced by the
    # snapshot age; rows without that evidence stay UNKNOWN. Dropping every row
    # at TTL expiry blanked the whole board between two refreshes.

    snapshot_age = _finite_nonnegative_age(board.get("age_seconds"))
    if board_state == "stale" and snapshot_age is None:
        # Without the age of a stale board, the probe clock cannot be advanced.
        # A missing/invalid clock is NOT equivalent to a fresh zero-second age.
        return board_state, {}
    snapshot_age_seconds = snapshot_age if snapshot_age is not None else 0.0
    by_id: dict[str, dict[str, Any]] = {}
    duplicates: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = row.get("id")
        if not isinstance(key, str) or not _ID.fullmatch(key):
            continue
        if key in by_id:
            duplicates.add(key)
        else:
            by_id[key] = row
    require_age = board_state == "stale"
    return board_state, {key: _verified_state(row, snapshot_age_seconds, require_age_evidence=require_age) for key, row in by_id.items() if key not in duplicates}


_RELEVANT_KINDS = ("Component", "Resource", "API")


def project_site_health_v2(
    catalog: SiteArchitectureCatalogV2,
    board: object,
) -> SiteHealthV2:
    """Ambiguous, stale or absent observations yield UNKNOWN, never FAIL."""
    board_state, states = verified_health_by_service_id(board)
    relevant_entities = [entity for entity in catalog.entities if entity.kind in _RELEVANT_KINDS]
    mapping = entity_row_ids(relevant_entities, board, set(states)) if states else {}
    entries = [SiteHealthServiceV2(entityRef=entity.entityRef, state=states.get(mapping.get(entity.entityRef, ""), "unknown")) for entity in relevant_entities]
    # Only independently verified rows reach the evidence list, even on a
    # stale aggregate board. An omitted clock is never fabricated.
    homelab = board.get("homelab", {}) if isinstance(board, dict) else {}
    rows = homelab.get("services", []) if isinstance(homelab, dict) else []
    by_id = {row["id"]: row for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str)} if isinstance(rows, list) else {}
    raw_age = board.get("age_seconds") if isinstance(board, dict) else None
    checked_age = _finite_nonnegative_age(raw_age)
    snapshot_age = checked_age if checked_age is not None else 0.0
    observations = []
    for entry in entries:
        if entry.state == "unknown":
            continue
        age = by_id.get(mapping.get(entry.entityRef, ""), {}).get("probe_age_seconds")
        checked_probe_age = _finite_nonnegative_age(age)
        age_seconds = math.ceil(checked_probe_age + snapshot_age) if checked_probe_age is not None else None
        observations.append(
            SiteHealthObservationV2(
                entityRef=entry.entityRef,
                state=entry.state,
                source="fastapi-board",
                freshness="fresh",
                ageSeconds=age_seconds,
            ),
        )
    return SiteHealthV2(
        catalogRevision=catalog.catalogRevision,
        boardState=board_state,
        services=entries,
        observations=observations,
    )


def with_cloud_observations(
    catalog: SiteArchitectureCatalogV2,
    projected: SiteHealthV2,
    relayed: dict[str, tuple[str, int]],
    http_fresh: dict[str, str],
    http_stale: dict[str, str],
    http_ages: dict[str, int] | None = None,
) -> SiteHealthV2:
    """Join only revision-validated evidence; HTTP reachability is not workload health."""
    if projected.catalogRevision != catalog.catalogRevision:
        raise ValueError("catalog/health revision mismatch")
    relevant = [entity for entity in catalog.entities if entity.kind in _RELEVANT_KINDS]
    counts = Counter(entity.metadata.name for entity in relevant)
    names = {entity.entityRef: entity.metadata.name for entity in relevant if counts[entity.metadata.name] == 1}
    observations = list(projected.observations)
    services = []
    has_fresh_relay = False
    for projected_entry in projected.services:
        entry = projected_entry
        relay = relayed.get(names.get(entry.entityRef, ""))
        if relay is not None:
            state, age = relay
            if state in ("ok", "warn", "fail", "scheduled") and 0 <= age < public_status_relay.TTL:
                fresh = age < public_status_relay.FRESH_SECONDS
                observations.append(
                    SiteHealthObservationV2(
                        entityRef=entry.entityRef,
                        state=state,
                        source="truenas-relay",
                        freshness="fresh" if fresh else "stale",
                        ageSeconds=age,
                    ),
                )
                # TrueNAS has the LAN vantage. Only use its verdict as a
                # fallback to a verified board row; stale history is not health.
                if fresh and entry.state == "unknown":
                    entry = entry.model_copy(update={"state": state})
                    has_fresh_relay = True
        public_state = http_fresh.get(entry.entityRef) or http_stale.get(entry.entityRef)
        if public_state in ("ok", "fail"):
            observations.append(
                SiteHealthObservationV2(
                    entityRef=entry.entityRef,
                    state=public_state,
                    source="public-http",
                    freshness="fresh" if entry.entityRef in http_fresh else "stale",
                    ageSeconds=(http_ages or {}).get(entry.entityRef),
                ),
            )
        services.append(entry)
    # A relay can supply a partial fresh board; entries without evidence remain UNKNOWN.
    board_state = "fresh" if has_fresh_relay and projected.boardState == "pending" else projected.boardState
    return SiteHealthV2(
        catalogRevision=projected.catalogRevision,
        boardState=board_state,
        services=services,
        observations=observations,
    )


async def fetch_site_health_v2(request: Request) -> SiteHealthV2:
    """Cloud consumes existing evidence, without starting LAN probe waves."""
    catalog = await fetch_site_catalog_v2()
    if not fastapi_cloud_runtime_detected(request.url.hostname):
        board = await health_board.get_health_board_snapshot(request)
        return project_site_health_v2(catalog, board)
    from nabla.api import public_status_light  # noqa: PLC0415 -- Cloud-only dependencies.

    board = await health_board.peek_public_health_board_snapshot(request)
    projected = project_site_health_v2(catalog, board)
    relay_enabled = os.getenv("TRUENAS_SERVICE_STATUS_RELAY_ENABLED", "").strip().lower() == "true"
    relayed, _ = await public_status_relay.read_observations(catalog.catalogRevision) if relay_enabled else ({}, 0.0)
    light_enabled = os.getenv("FASTAPI_CLOUD_PUBLIC_LIGHT_PROBES_ENABLED", "true").strip().lower() == "true"
    if not light_enabled:
        return with_cloud_observations(catalog, projected, relayed, {}, {})
    await public_status_light.hydrate(catalog.catalogRevision)
    return with_cloud_observations(
        catalog,
        projected,
        relayed,
        public_status_light.fresh_public_states(catalog.catalogRevision),
        public_status_light.last_known_public_states(catalog.catalogRevision),
        public_status_light.public_observation_ages(catalog.catalogRevision),
    )
