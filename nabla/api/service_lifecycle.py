"""Conservative endoflife.date cycle evidence for the OWNER version report."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

_CYCLE = re.compile(r"^v?[0-9]{1,8}(?:\.[0-9]{1,8}){0,2}$")
_PINNED_VERSION = re.compile(r"^v?[0-9]{1,8}\.[0-9]{1,8}\.[0-9]{1,8}$")


def _fresh_source(payload: dict[str, Any], now: datetime) -> bool:
    value = payload.get("generated_at")
    if not isinstance(value, str):
        return False
    try:
        generated = datetime.fromisoformat(value)
        return generated.tzinfo is not None and timedelta(0) <= now - generated <= timedelta(days=2)
    except (ValueError, OverflowError):
        return False


def lifecycle_evidence(payload: object, *, now: datetime) -> dict[str, Any]:
    """Reuse the product response; never invent support or official LTS."""
    if not isinstance(payload, dict) or not _fresh_source(payload, now):
        return {}
    result = payload.get("result")
    releases = result.get("releases") if isinstance(result, dict) else None
    if not isinstance(releases, list) or not releases or len(releases) > 150:
        return {}
    if any(not isinstance(item, dict) for item in releases):
        return {}
    cycles = [{key: item.get(key) for key in ("name", "isLts", "isEol", "isMaintained", "eolFrom", "latest")} for item in releases]
    return {"cycles": cycles, "generatedAt": payload["generated_at"]}


def lts_policy_state(evidence: dict[str, Any] | None) -> str:
    """No LTS listed is distinct from expired LTS and missing evidence."""
    cycles = (evidence or {}).get("cycles")
    if not isinstance(cycles, list) or not cycles:
        return "unknown"
    if any(not isinstance(cycle, dict) or type(cycle.get("isLts")) is not bool for cycle in cycles):
        return "unknown"
    lts = [cycle for cycle in cycles if cycle["isLts"]]
    if not lts:
        return "no_lts_listed"
    if any(cycle.get("isEol") is False and cycle.get("isMaintained") is True for cycle in lts):
        return "maintained_lts"
    if all(cycle.get("isEol") is True or cycle.get("isMaintained") is False for cycle in lts):
        return "no_maintained_lts"
    return "unknown"


def _cycle_matches(cycle: object, version: str) -> bool:
    if not isinstance(cycle, dict):
        return False
    name = cycle.get("name")
    if not isinstance(name, str) or not _CYCLE.fullmatch(name):
        return False
    prefix = name.removeprefix("v")
    return version == prefix or version.startswith(prefix + ".")


def _cycle_support(cycle: dict[str, Any], version: str, today: date) -> str:
    latest = cycle.get("latest")
    latest_name = latest.get("name") if isinstance(latest, dict) else None
    if not isinstance(latest_name, str) or not _PINNED_VERSION.fullmatch(latest_name):
        return "unknown"
    if not _cycle_matches(cycle, latest_name.removeprefix("v")):
        return "unknown"
    if tuple(map(int, version.split("."))) > tuple(map(int, latest_name.removeprefix("v").split("."))):
        return "unknown"
    end = cycle.get("eolFrom")
    if isinstance(end, str):
        try:
            if date.fromisoformat(end) < today and cycle.get("isEol") is not True:
                return "unknown"  # source dates and flags disagree
        except ValueError:
            return "unknown"
    if cycle.get("isEol") is True:
        return "eol"
    if cycle.get("isEol") is False and cycle.get("isMaintained") is True:
        return "maintained"
    return "unknown"


def support_state(tag: str, evidence: dict[str, Any] | None, *, today: date, stale: bool = False) -> str:
    """Only unambiguous numeric release cycles; never infer from a floating tag."""
    if stale:
        return "stale"
    if not _PINNED_VERSION.fullmatch(tag):
        return "unknown"
    cycles = (evidence or {}).get("cycles")
    if not isinstance(cycles, list):
        return "unknown"
    version = tag.removeprefix("v")
    matches = [cycle for cycle in cycles if _cycle_matches(cycle, version)]
    return _cycle_support(matches[0], version, today) if len(matches) == 1 else "unknown"
