#!/usr/bin/env python3
"""Compare two saved `GET /api/ui/services` snapshots (Cloud vs TrueNAS) offline.

H05 reception helper: no network I/O. Checks that the five states add up to the
service rows, then lists the services whose presence or state differ so that
each gap can be explained (lifecycle, visibility, probe, revision).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

STATES = ("ok", "warn", "fail", "unknown", "scheduled")
MAX_BYTES = 5 * 1024 * 1024
REVISION_PATTERN = re.compile(r"sha256:[0-9a-f]{64}\Z")
BOARD_STATES = frozenset(("fresh", "stale", "pending"))


def load_snapshot(path: Path) -> dict[str, Any]:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name}: file exceeds size limit")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("services"), list):
        raise ValueError(f"{path.name}: missing 'services' list")
    return data


def validate_snapshot(data: dict[str, Any], origin: str) -> None:
    revision = data.get("catalogRevision")
    if not isinstance(revision, str) or not REVISION_PATTERN.fullmatch(revision):
        raise ValueError(f"{origin}: missing or invalid catalogRevision")
    board_state = data.get("boardState")
    if not isinstance(board_state, str) or board_state not in BOARD_STATES:
        raise ValueError(f"{origin}: missing or invalid boardState")


def summarize(data: dict[str, Any], *, indexed: dict[str, str] | None = None) -> dict[str, Any]:
    rows = data["services"]
    counts = Counter(indexed.values()) if indexed is not None else Counter(str(row.get("state")) for row in rows if isinstance(row, dict))
    unexpected = sorted(set(counts) - set(STATES))
    total = len(rows)
    return {
        "boardState": data.get("boardState"),
        "catalogRevision": data.get("catalogRevision"),
        "total": total,
        "states": {state: counts.get(state, 0) for state in STATES},
        "sum_matches": not unexpected and sum(counts.get(s, 0) for s in STATES) == total,
        "unexpected_states": unexpected,
        "provenance": _provenance(data),
    }


def _is_nonnegative_finite(value: Any) -> bool:
    """Accept real finite nonnegative numbers, never bool or a numeric string."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value >= 0
    return isinstance(value, float) and math.isfinite(value) and value >= 0


def _provenance(data: dict[str, Any]) -> dict[str, Any]:
    """Cache source and age of the observation; absent data stays ``None`` (never 0)."""
    cache = data.get("probe_cache")
    cache = cache if isinstance(cache, dict) else {}
    age = cache.get("age_seconds")
    valid_age = _is_nonnegative_finite(age)
    source = cache.get("source")
    return {"source": source if isinstance(source, str) else None, "ageSeconds": age if valid_age else None}


def _index_services(data: dict[str, Any], origin: str) -> dict[str, str]:
    """Fail closed on duplicate or malformed names; never silently overwrite evidence."""
    result: dict[str, str] = {}
    for index, row in enumerate(data["services"]):
        if not isinstance(row, dict):
            raise ValueError(f"{origin}: invalid service row at index {index}")
        name, state = row.get("name"), row.get("state")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{origin}: missing service name at index {index}")
        if name in result:
            raise ValueError(f"{origin}: duplicate service name {name!r}")
        if state not in STATES:
            raise ValueError(f"{origin}: invalid state for {name!r}: {state!r}")
        result[name] = state
    return result


def compare(cloud: dict[str, Any], truenas: dict[str, Any]) -> dict[str, Any]:
    return _compare_indexed(cloud, truenas, _index_services(cloud, "cloud"), _index_services(truenas, "truenas"))


def _compare_indexed(
    cloud: dict[str, Any], truenas: dict[str, Any], c_states: dict[str, str], t_states: dict[str, str]
) -> dict[str, Any]:
    return {
        "same_revision": cloud.get("catalogRevision") == truenas.get("catalogRevision"),
        "only_cloud": sorted(set(c_states) - set(t_states)),
        "only_truenas": sorted(set(t_states) - set(c_states)),
        "state_diff": {name: {"cloud": c_states[name], "truenas": t_states[name]} for name in sorted(set(c_states) & set(t_states)) if c_states[name] != t_states[name]},
    }


def _max_age(value: str) -> float:
    """Reject NaN/inf/negative limits: ``age > nan`` is always False and would accept any age."""
    try:
        limit = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid number: {value!r}") from exc
    if not _is_nonnegative_finite(limit):
        raise argparse.ArgumentTypeError(f"must be a finite number >= 0: {value!r}")
    return limit


def _positive_int(value: str) -> int:
    """Reject 0/negative totals: a zero expectation would validate two empty boards."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid integer: {value!r}") from exc
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be an integer >= 1: {value!r}")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cloud", type=Path)
    parser.add_argument("truenas", type=Path)
    parser.add_argument(
        "--expect-total",
        type=_positive_int,
        default=None,
        help="expected number of public services in each snapshot (H05: 26); exit 1 on mismatch",
    )
    parser.add_argument(
        "--require-same-revision",
        action="store_true",
        help="exit 1 when catalogRevision differs: the service gaps are then not comparable (H05)",
    )
    parser.add_argument(
        "--require-fresh",
        action="store_true",
        help="exit 1 when a snapshot boardState is not 'fresh' (stale/pending data after wake-up is not a valid reception, H05)",
    )
    parser.add_argument(
        "--max-age-seconds",
        type=_max_age,
        default=None,
        help="exit 1 when a snapshot's probe_cache age is missing or above this limit (H05: freshness after wake-up)",
    )
    parser.add_argument(
        "--fail-on-gap",
        action="store_true",
        help="exit 1 when a service exists on one side only or its state differs (H05: every gap must be explained)",
    )
    parser.add_argument(
        "--explained",
        action="append",
        default=[],
        metavar="NAME",
        help="service name whose gap is already explained (repeatable); ignored by --fail-on-gap (H05)",
    )
    args = parser.parse_args(argv)
    if args.explained and not args.fail_on_gap:
        parser.error("--explained requires --fail-on-gap (otherwise the explanation is silently ignored)")
    try:
        cloud, truenas = load_snapshot(args.cloud), load_snapshot(args.truenas)
        validate_snapshot(cloud, "cloud")
        validate_snapshot(truenas, "truenas")
        c_states = _index_services(cloud, "cloud")
        t_states = _index_services(truenas, "truenas")
        report = {
            "cloud": summarize(cloud, indexed=c_states),
            "truenas": summarize(truenas, indexed=t_states),
            "diff": _compare_indexed(cloud, truenas, c_states, t_states),
        }
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERREUR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    ok = report["cloud"]["sum_matches"] and report["truenas"]["sum_matches"]
    if args.expect_total is not None:
        for side in ("cloud", "truenas"):
            if report[side]["total"] != args.expect_total:
                print(f"ERREUR: {side} compte {report[side]['total']} services, attendu {args.expect_total}", file=sys.stderr)
                ok = False
    if args.require_same_revision and not report["diff"]["same_revision"]:
        print("ERREUR: catalogRevision différente entre Cloud et TrueNAS, écarts non comparables", file=sys.stderr)
        ok = False
    if args.require_fresh:
        for side in ("cloud", "truenas"):
            if report[side]["boardState"] != "fresh":
                print(f"ERREUR: boardState {report[side]['boardState']!r} côté {side}, 'fresh' exigé", file=sys.stderr)
                ok = False
    if args.max_age_seconds is not None:
        for side in ("cloud", "truenas"):
            age = report[side]["provenance"]["ageSeconds"]
            if age is None:
                print(f"ERREUR: âge d'observation absent côté {side} (NOT_RUN, pas zéro)", file=sys.stderr)
                ok = False
            elif age > args.max_age_seconds:
                print(f"ERREUR: observation {side} vieille de {age}s, maximum {args.max_age_seconds}s", file=sys.stderr)
                ok = False
    diff = report["diff"]
    explained = set(args.explained)
    only_cloud = [n for n in diff["only_cloud"] if n not in explained]
    only_truenas = [n for n in diff["only_truenas"] if n not in explained]
    state_diff = [n for n in diff["state_diff"] if n not in explained]
    all_gaps = set(diff["only_cloud"]) | set(diff["only_truenas"]) | set(diff["state_diff"])
    stale = sorted(explained - all_gaps)
    if args.fail_on_gap and stale:
        print(f"ERREUR: explications sans écart correspondant (périmées ou erronées) : {', '.join(stale)}", file=sys.stderr)
        ok = False
    if args.fail_on_gap and (only_cloud or only_truenas or state_diff):
        print(
            f"ERREUR: écarts Cloud/TrueNAS non expliqués : {len(only_cloud)} seulement Cloud, {len(only_truenas)} seulement TrueNAS, {len(state_diff)} états différents",
            file=sys.stderr,
        )
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
