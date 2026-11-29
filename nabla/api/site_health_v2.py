"""Only SERVICE-allowlisted Backstage v2 health states; never expose raw probes."""

from __future__ import annotations

from collections import Counter
import math
import re
from typing import Any, Literal

from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field

from nabla.api import health_board
from nabla.api.site_architecture_catalog import (
    SiteArchitectureCatalogV2,
    fetch_site_catalog_v2,
)

# "scheduled": a night-window App outside its window (not an outage).
State = Literal["ok", "warn", "fail", "unknown", "scheduled"]
BoardState = Literal["fresh", "stale", "pending"]
_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class SiteHealthServiceV2(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    entityRef: str = Field(pattern=r"^(component|resource|api):[a-z0-9-]+/[a-z0-9-]+$")
    state: State


class SiteHealthV2(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    schemaVersion: Literal[2] = 2
    model: Literal["backstage-health"] = "backstage-health"
    catalogRevision: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    boardState: BoardState
    services: list[SiteHealthServiceV2] = Field(max_length=2000)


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
        if not math.isfinite(age) or not math.isfinite(limit):
            return "unknown"
        if limit <= 0 or age + snapshot_age_seconds >= limit:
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

    raw_age = board.get("age_seconds")
    snapshot_age_seconds = max(0.0, float(raw_age)) if isinstance(raw_age, (int, float)) and not isinstance(raw_age, bool) and math.isfinite(raw_age) else 0.0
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


def _unique_row_refs(board: object) -> dict[str, str]:
    """Map a Backstage ``entity_ref`` to the single board row id that declares it."""
    homelab = board.get("homelab") if isinstance(board, dict) else None
    rows = homelab.get("services") if isinstance(homelab, dict) else None
    seen: dict[str, str | None] = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        ref, key = row.get("entity_ref"), row.get("id")
        if isinstance(ref, str) and isinstance(key, str):
            # A reference claimed by two rows is ambiguous: drop it.
            seen[ref] = key if ref not in seen else None
    return {ref: key for ref, key in seen.items() if key is not None}


_RELEVANT_KINDS = ("Component", "Resource", "API")
# Declared but intentionally not running: excluded from public health counts.
_RETIRED_LIFECYCLES = frozenset({"retired", "deprecated"})


def entity_row_ids(entities: list[Any], board: object, observed: set[str] | None = None) -> dict[str, str]:
    """Map each entity reference to the single board row that describes it.

    Prefer the row's declared entity_ref (row ids can differ from entity names,
    e.g. ``honeypot-public`` -> ``component:default/honeypot``), then fall back
    to a unique name. One row is never assigned to two entities.
    """
    homelab = board.get("homelab") if isinstance(board, dict) else None
    rows = homelab.get("services") if isinstance(homelab, dict) else None
    row_ids = {row.get("id") for row in rows if isinstance(row, dict)} if isinstance(rows, list) else set()
    available = row_ids if observed is None else observed
    ref_ids = _unique_row_refs(board)
    by_ref = {entity.entityRef: ref_ids[entity.entityRef] for entity in entities if ref_ids.get(entity.entityRef) in available}
    claimed = set(by_ref.values())
    name_counts = Counter(entity.metadata.name for entity in entities)
    mapping = dict(by_ref)
    for entity in entities:
        name = entity.metadata.name
        if entity.entityRef not in mapping and name_counts[name] == 1 and name not in claimed and name in available:
            mapping[entity.entityRef] = name
    return mapping


def inactive_entity_refs(entities: list[Any], board: object) -> set[str]:
    """Entities declared retired, or whose row says retired or planned/disabled and not running."""
    homelab = board.get("homelab") if isinstance(board, dict) else None
    rows = homelab.get("services") if isinstance(homelab, dict) else None
    not_deployed = (
        {row.get("id") for row in rows if isinstance(row, dict) and (row.get("not_deployed") is True or row.get("lifecycle_state") == "retired")}
        if isinstance(rows, list)
        else set()
    )
    mapping = entity_row_ids(entities, board)
    return {entity.entityRef for entity in entities if entity.spec.get("lifecycle") in _RETIRED_LIFECYCLES or mapping.get(entity.entityRef) in not_deployed}


def project_site_health_v2(
    catalog: SiteArchitectureCatalogV2,
    board: object,
) -> SiteHealthV2:
    """Ambiguous, stale or absent observations yield UNKNOWN, never FAIL."""
    board_state, states = verified_health_by_service_id(board)
    relevant_entities = [entity for entity in catalog.entities if entity.kind in _RELEVANT_KINDS]
    mapping = entity_row_ids(relevant_entities, board, set(states)) if states else {}
    entries = [SiteHealthServiceV2(entityRef=entity.entityRef, state=states.get(mapping.get(entity.entityRef, ""), "unknown")) for entity in relevant_entities]
    return SiteHealthV2(
        catalogRevision=catalog.catalogRevision,
        boardState=board_state,
        services=entries,
    )


async def fetch_site_health_v2(request: Request) -> SiteHealthV2:
    """Project the shared board snapshot; health_board keeps its provider imports lazy."""
    catalog = await fetch_site_catalog_v2()
    board = await health_board.get_health_board_snapshot(request)
    return project_site_health_v2(catalog, board)
