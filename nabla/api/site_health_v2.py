"""Only SERVICE-allowlisted Backstage v2 health states; never expose raw probes."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
import math
import os
import re
from typing import Any, Literal, cast

from fastapi import Request
from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, model_serializer, model_validator

from nabla.api import health_board, public_status_relay
from nabla.api.runtime_environment import fastapi_cloud_runtime_detected
from nabla.api.site_architecture_catalog import (
    SiteArchitectureCatalogV2,
    fetch_catalog_v2_source,
    fetch_site_catalog_v2,
    operational_states,
)
from nabla.api.site_health_visibility import _RETIRED_LIFECYCLES, entity_row_ids

# "scheduled": a night-window App outside its window (not an outage).
State = Literal["ok", "warn", "fail", "unknown", "scheduled"]
BoardState = Literal["fresh", "stale", "pending"]
_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
# ARCH-01 : pourquoi un service est UNKNOWN, par priorité décroissante. Le cycle
# de vie déclaré prime toujours sur les observations ; énumération fermée, sans URL.
UnknownReason = Literal["retired", "planned", "disabled", "not_deployed", "ambiguous", "stale_evidence", "not_observed", "no_evidence"]
_REASON_ORDER: tuple[UnknownReason, ...] = ("retired", "planned", "disabled", "not_deployed", "ambiguous", "stale_evidence", "not_observed", "no_evidence")


def _first_reason(candidates: set[str]) -> UnknownReason:
    return next((reason for reason in _REASON_ORDER if reason in candidates), "no_evidence")


class _HealthEntryV2(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    entityRef: str = Field(pattern=r"^(component|resource|api):[a-z0-9-]+/[a-z0-9-]+$")
    state: State


class SiteHealthServiceV2(_HealthEntryV2):
    # Additif : absent du JSON hors UNKNOWN, les consommateurs actuels l'ignorent.
    reason: UnknownReason | None = None

    @model_validator(mode="after")
    def _reason_only_when_unknown(self) -> SiteHealthServiceV2:
        if self.reason is not None and self.state != "unknown":
            raise ValueError("reason is only allowed for unknown services")
        return self

    @model_serializer(mode="wrap")
    def _omit_empty_reason(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if data.get("reason") is None:
            data.pop("reason", None)
        return data


class SiteHealthObservationV2(_HealthEntryV2):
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


def _unknown_reasons(
    entities: list[Any],
    board: object,
    board_state: BoardState,
    rows: list[Any],
    lifecycles: Mapping[str, str],
) -> dict[str, UnknownReason]:
    """Raison de chaque entité si elle reste UNKNOWN ; ne change jamais un état."""
    row_list = [row for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str)]
    by_id = {row["id"]: row for row in row_list}
    id_counts = Counter(row["id"] for row in row_list)
    ref_counts = Counter(row.get("entity_ref") for row in row_list)
    name_counts = Counter(entity.metadata.name for entity in entities)
    any_row = entity_row_ids(entities, board)
    reasons: dict[str, UnknownReason] = {}
    for entity in entities:
        ref, name = entity.entityRef, entity.metadata.name
        row = by_id.get(any_row.get(ref, ""), {})
        found: set[str] = set()
        label = lifecycles.get(ref)
        if label in ("retired", "planned", "disabled"):
            found.add(label)
        if entity.spec.get("lifecycle") in _RETIRED_LIFECYCLES or row.get("lifecycle_state") == "retired":
            found.add("retired")
        if row.get("lifecycle") in ("planned", "disabled"):
            found.add(row["lifecycle"])
        if row.get("not_deployed") is True:
            found.add("not_deployed")
        if ref_counts[ref] > 1 or id_counts[any_row.get(ref, name)] > 1 or (ref not in any_row and name_counts[name] > 1):
            found.add("ambiguous")
        if row and (board_state == "stale" or _row_evidence_expired(row)):
            found.add("stale_evidence")
        if not row and board_state != "pending":
            found.add("not_observed")
        reasons[ref] = _first_reason(found)
    return reasons


def _row_evidence_expired(row: dict[str, Any]) -> bool:
    """Une preuve existe mais a expiré (drapeau stale ou âge >= limite)."""
    if row.get("observation_stale") is True or row.get("probe_stale") is True:
        return True
    age, limit = _finite_nonnegative_age(row.get("probe_age_seconds")), _finite_nonnegative_age(row.get("probe_stale_after_seconds"))
    return age is not None and limit is not None and age >= limit


def project_site_health_v2(
    catalog: SiteArchitectureCatalogV2,
    board: object,
    lifecycles: Mapping[str, str] | None = None,
) -> SiteHealthV2:
    """Ambiguous, stale or absent observations yield UNKNOWN, never FAIL.

    ``lifecycles`` : état opérationnel par entityRef (label du catalogue source),
    seulement pour expliquer un UNKNOWN.
    """
    board_state, states = verified_health_by_service_id(board)
    relevant_entities = [entity for entity in catalog.entities if entity.kind in _RELEVANT_KINDS]
    mapping = entity_row_ids(relevant_entities, board, set(states)) if states else {}
    homelab = board.get("homelab", {}) if isinstance(board, dict) else {}
    rows = homelab.get("services", []) if isinstance(homelab, dict) else []
    rows = rows if isinstance(rows, list) else []
    reasons = _unknown_reasons(relevant_entities, board, board_state, rows, lifecycles or {})
    entries = []
    for entity in relevant_entities:
        state = states.get(mapping.get(entity.entityRef, ""), "unknown")
        entries.append(SiteHealthServiceV2(entityRef=entity.entityRef, state=state, reason=reasons[entity.entityRef] if state == "unknown" else None))
    # Only independently verified rows reach the evidence list, even on a
    # stale aggregate board. An omitted clock is never fabricated.
    by_id = {row["id"]: row for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str)}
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


def _relay_reason(previous: UnknownReason | None, relay: tuple[str, int] | None, relay_present: bool) -> UnknownReason:
    """Complète la raison projetée avec le relais TrueNAS, sans jamais changer l'état."""
    reasons: set[str] = {previous} if previous else set()
    if relay is None:
        # Relais présent mais sans ligne pour cette entité.
        if relay_present:
            reasons.add("not_observed")
    elif relay[0] == "inactive":
        # Déclaré non déployé côté TrueNAS.
        reasons.add("not_deployed")
    elif relay[0] in ("ok", "warn", "fail", "scheduled") and relay[1] >= public_status_relay.FRESH_SECONDS:
        reasons.add("stale_evidence")
    return _first_reason(reasons)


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
                        state=cast("Any", state),
                        source="truenas-relay",
                        freshness="fresh" if fresh else "stale",
                        ageSeconds=age,
                    ),
                )
                # TrueNAS has the LAN vantage. Only use its verdict as a
                # fallback to a verified board row; stale history is not health.
                if fresh and entry.state == "unknown":
                    entry = entry.model_copy(update={"state": state, "reason": None})
                    has_fresh_relay = True
        if entry.state == "unknown":
            entry = entry.model_copy(update={"reason": _relay_reason(entry.reason, relay, bool(relayed))})
        public_state = http_fresh.get(entry.entityRef) or http_stale.get(entry.entityRef)
        if public_state in ("ok", "fail"):
            observations.append(
                SiteHealthObservationV2(
                    entityRef=entry.entityRef,
                    state=cast("Any", public_state),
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
    # Même cache vérifié que le catalogue : aucune requête réseau supplémentaire.
    source = await fetch_catalog_v2_source()
    lifecycles = operational_states(source) if source.get("catalogRevision") == catalog.catalogRevision else {}
    if not fastapi_cloud_runtime_detected(request.url.hostname):
        board = await health_board.get_health_board_snapshot(request)
        return project_site_health_v2(catalog, board, lifecycles)
    from nabla.api import public_status_light  # noqa: PLC0415 -- Cloud-only dependencies.

    board = await health_board.peek_public_health_board_snapshot(request)
    projected = project_site_health_v2(catalog, board, lifecycles)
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
