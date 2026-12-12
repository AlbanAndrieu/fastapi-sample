"""Pure catalog-to-board mapping and visibility policy shared by API and relay.

No dependency on the service relay, health projector, private probes or network.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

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
    # A row explicitly claiming any ref must not fall back to another name,
    # even when the claim is ambiguous or absent from this catalog.
    claimed = (
        {row.get("id") for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str) and isinstance(row.get("entity_ref"), str)} if isinstance(rows, list) else set()
    )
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


