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


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate keys before a newer field can overwrite evidence."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("nonfinite JSON number")
    return number


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant: {value}")


def load_snapshot(path: Path, key: str = "services") -> dict[str, Any]:
    # Read a bounded number of bytes, not a size check followed by an
    # unbounded read from a file that might be replaced in between.
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"{path.name}: file exceeds size limit")
    data = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_unique_pairs,
        parse_float=_finite_float,
        parse_constant=_reject_json_constant,
    )
    if not isinstance(data, dict) or not isinstance(data.get(key), list):
        raise ValueError(f"{path.name}: missing '{key}' list")
    return data


def validate_snapshot(data: dict[str, Any], origin: str) -> None:
    revision = data.get("catalogRevision")
    if not isinstance(revision, str) or not REVISION_PATTERN.fullmatch(revision):
        raise ValueError(f"{origin}: missing or invalid catalogRevision")
    board_state = data.get("boardState")
    if not isinstance(board_state, str) or board_state not in BOARD_STATES:
        raise ValueError(f"{origin}: missing or invalid boardState")
    if "catalogSource" in data and data["catalogSource"] not in ("backstage-v2", "bootstrap-snapshot"):
        raise ValueError(f"{origin}: invalid catalogSource")


def summarize(data: dict[str, Any], *, indexed: dict[str, str] | None = None) -> dict[str, Any]:
    rows = data["services"]
    counts = Counter(indexed.values()) if indexed is not None else Counter(str(row.get("state")) for row in rows if isinstance(row, dict))
    unexpected = sorted(set(counts) - set(STATES))
    total = len(rows)
    return {
        "boardState": data.get("boardState"),
        "catalogRevision": data.get("catalogRevision"),
        "catalogSource": data.get("catalogSource"),
        "total": total,
        "states": {state: counts.get(state, 0) for state in STATES},
        "sum_matches": not unexpected and sum(counts.get(s, 0) for s in STATES) == total,
        "unexpected_states": unexpected,
        "provenance": _provenance(data),
        "relay": _relay(data),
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
    valid_source = isinstance(source, str) and bool(source.strip())
    return {"source": source if valid_source else None, "ageSeconds": age if valid_age else None}


def _relay(data: dict[str, Any]) -> dict[str, Any]:
    """Relais TrueNAS reçu par le Cloud ; une valeur absente reste ``None`` (jamais 0)."""
    rows, age = data.get("relayRows"), data.get("relayAgeSeconds")
    return {
        "rows": rows if isinstance(rows, int) and not isinstance(rows, bool) and rows >= 0 else None,
        "ageSeconds": age if _is_nonnegative_finite(age) else None,
    }


def _index_services(data: dict[str, Any], origin: str) -> dict[str, str]:
    """Fail closed on duplicate or malformed names; never silently overwrite evidence."""
    result: dict[str, str] = {}
    for index, row in enumerate(data["services"]):
        if not isinstance(row, dict):
            raise ValueError(f"{origin}: invalid service row at index {index}")
        name, state = row.get("name"), row.get("state")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{origin}: missing service name at index {index}")
        if name != name.strip():
            raise ValueError(f"{origin}: noncanonical service name {name!r}")
        if name in result:
            raise ValueError(f"{origin}: duplicate service name {name!r}")
        if state not in STATES:
            raise ValueError(f"{origin}: invalid state for {name!r}: {state!r}")
        result[name] = state
    return result


def compare(cloud: dict[str, Any], truenas: dict[str, Any]) -> dict[str, Any]:
    return _compare_indexed(cloud, truenas, _index_services(cloud, "cloud"), _index_services(truenas, "truenas"))


def _compare_indexed(
    cloud: dict[str, Any],
    truenas: dict[str, Any],
    c_states: dict[str, str],
    t_states: dict[str, str],
) -> dict[str, Any]:
    return {
        "same_revision": cloud.get("catalogRevision") == truenas.get("catalogRevision"),
        "only_cloud": sorted(set(c_states) - set(t_states)),
        "only_truenas": sorted(set(t_states) - set(c_states)),
        "state_diff": {name: {"cloud": c_states[name], "truenas": t_states[name]} for name in sorted(set(c_states) & set(t_states)) if c_states[name] != t_states[name]},
    }


def relay_fidelity(cloud: dict[str, Any], health: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    """Compare each Cloud UI state with the TrueNAS relay verdict Cloud holds for it.

    ``health`` is Cloud's authenticated ``/api/site/health/v2``; ``catalog`` is
    the canonical Backstage graph that maps public titles to entity refs. A
    title or name shared by two entities is never matched.
    """
    revision = cloud["catalogRevision"]
    for origin, data in (("health-v2", health), ("catalog", catalog)):
        if data.get("catalogRevision") != revision:
            raise ValueError(f"{origin}: catalogRevision differs from the Cloud snapshot")
    entities = [e for e in catalog["entities"] if isinstance(e, dict) and e.get("kind") in ("API", "Component", "Resource")]
    metadata = [e.get("metadata") if isinstance(e.get("metadata"), dict) else {} for e in entities]
    names = Counter(m.get("name") for m in metadata)
    titles = Counter(m.get("title") or m.get("name") for m in metadata)
    ref_by_title = {
        m.get("title") or m.get("name"): e.get("entityRef")
        for e, m in zip(entities, metadata, strict=True)
        if titles[m.get("title") or m.get("name")] == 1 and names[m.get("name")] == 1
    }
    relayed = {o["entityRef"]: o["state"] for o in health["observations"] if isinstance(o, dict) and o.get("source") == "truenas-relay" and isinstance(o.get("entityRef"), str)}
    checked = {name: (state, relayed[ref]) for name, state in _index_services(cloud, "cloud").items() if (ref := ref_by_title.get(name)) in relayed}
    mismatches = {name: {"cloud": ui, "relay": relay} for name, (ui, relay) in sorted(checked.items()) if ui != relay}
    return {"relayed": len(checked), "mismatches": mismatches}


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


def _build_parser() -> argparse.ArgumentParser:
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
        "--require-live-catalog",
        action="store_true",
        help="exit 1 unless both catalogs come from backstage-v2, not bootstrap-snapshot",
    )
    parser.add_argument(
        "--require-provenance",
        action="store_true",
        help="exit 1 unless both observations include a nonblank source and finite nonnegative age",
    )
    parser.add_argument(
        "--max-cloud-relay-age",
        type=_max_age,
        default=None,
        metavar="SECONDS",
        help="exit 1 unless the Cloud snapshot carries a non-empty TrueNAS relay younger than this (H05: 'fresh' from public probes alone is not a relay)",
    )
    parser.add_argument(
        "--relay-fidelity",
        nargs=2,
        type=Path,
        metavar=("HEALTH_V2", "CATALOG"),
        help="exit 1 unless every Cloud UI state equals the TrueNAS relay verdict Cloud holds (H05: Cloud applies the relay)",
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

    return parser


def _report(cloud: dict[str, Any], truenas: dict[str, Any]) -> dict[str, Any]:
    c_states = _index_services(cloud, "cloud")
    t_states = _index_services(truenas, "truenas")
    return {
        "cloud": summarize(cloud, indexed=c_states),
        "truenas": summarize(truenas, indexed=t_states),
        "diff": _compare_indexed(cloud, truenas, c_states, t_states),
    }


def _check_board_requirements(report: dict[str, Any], args: argparse.Namespace) -> bool:
    ok = report["cloud"]["sum_matches"] and report["truenas"]["sum_matches"]
    for side in ("cloud", "truenas"):
        board = report[side]
        if args.expect_total is not None and board["total"] != args.expect_total:
            print(f"ERREUR: {side} compte {board['total']} services, attendu {args.expect_total}", file=sys.stderr)
            ok = False
        if args.require_fresh and board["boardState"] != "fresh":
            print(f"ERREUR: boardState {board['boardState']!r} côté {side}, 'fresh' exigé", file=sys.stderr)
            ok = False
    if args.max_cloud_relay_age is not None:
        relay = report["cloud"]["relay"]
        if not relay["rows"] or relay["ageSeconds"] is None:
            print(f"ERREUR: aucun relais TrueNAS appliqué côté Cloud (lignes={relay['rows']}, NOT_RUN)", file=sys.stderr)
            ok = False
        elif relay["ageSeconds"] > args.max_cloud_relay_age:
            print(f"ERREUR: relais Cloud vieux de {relay['ageSeconds']}s, maximum {args.max_cloud_relay_age}s", file=sys.stderr)
            ok = False
    if args.require_same_revision and not report["diff"]["same_revision"]:
        print("ERREUR: catalogRevision différente entre Cloud et TrueNAS, écarts non comparables", file=sys.stderr)
        ok = False
    return ok


def _check_provenance(report: dict[str, Any], args: argparse.Namespace) -> bool:
    ok = True
    for side in ("cloud", "truenas"):
        board = report[side]
        provenance = board["provenance"]
        age = provenance["ageSeconds"]
        if args.require_live_catalog and board["catalogSource"] != "backstage-v2":
            print(f"ERREUR: {side} n'utilise pas le catalogue Backstage live", file=sys.stderr)
            ok = False
        if args.require_provenance and (provenance["source"] is None or age is None):
            print(f"ERREUR: provenance {side} absente ou invalide (NOT_RUN)", file=sys.stderr)
            ok = False
        if args.max_age_seconds is not None:
            if age is None:
                print(f"ERREUR: âge d'observation absent côté {side} (NOT_RUN, pas zéro)", file=sys.stderr)
                ok = False
            elif age > args.max_age_seconds:
                print(f"ERREUR: observation {side} vieille de {age}s, maximum {args.max_age_seconds}s", file=sys.stderr)
                ok = False
    return ok


def _check_gaps(report: dict[str, Any], args: argparse.Namespace) -> bool:
    diff = report["diff"]
    explained = set(args.explained)
    only_cloud = [name for name in diff["only_cloud"] if name not in explained]
    only_truenas = [name for name in diff["only_truenas"] if name not in explained]
    state_diff = [name for name in diff["state_diff"] if name not in explained]
    all_gaps = set(diff["only_cloud"]) | set(diff["only_truenas"]) | set(diff["state_diff"])
    stale = sorted(explained - all_gaps)
    ok = True
    if args.fail_on_gap and stale:
        print(f"ERREUR: explications sans écart correspondant (périmées ou erronées) : {', '.join(stale)}", file=sys.stderr)
        ok = False
    if args.fail_on_gap and (only_cloud or only_truenas or state_diff):
        print(
            f"ERREUR: écarts Cloud/TrueNAS non expliqués : {len(only_cloud)} seulement Cloud, {len(only_truenas)} seulement TrueNAS, {len(state_diff)} états différents",
            file=sys.stderr,
        )
        ok = False
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.explained and not args.fail_on_gap:
        parser.error("--explained requires --fail-on-gap (otherwise the explanation is silently ignored)")
    try:
        cloud, truenas = load_snapshot(args.cloud), load_snapshot(args.truenas)
        validate_snapshot(cloud, "cloud")
        validate_snapshot(truenas, "truenas")
        report = _report(cloud, truenas)
        if args.relay_fidelity:
            health = load_snapshot(args.relay_fidelity[0], key="observations")
            catalog = load_snapshot(args.relay_fidelity[1], key="entities")
            report["relay_fidelity"] = relay_fidelity(cloud, health, catalog)
    except (OSError, ValueError, KeyError, UnicodeError) as exc:
        print(f"ERREUR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    board_ok = _check_board_requirements(report, args)
    provenance_ok = _check_provenance(report, args)
    gaps_ok = _check_gaps(report, args)
    fidelity = report.get("relay_fidelity")
    fidelity_ok = fidelity is None or (fidelity["relayed"] > 0 and not fidelity["mismatches"])
    if not fidelity_ok:
        print(f"ERREUR: la vue Cloud ne reprend pas le relais ({fidelity['relayed']} relayés, {len(fidelity['mismatches'])} écarts)", file=sys.stderr)
    return 0 if board_ok and provenance_ok and gaps_ok and fidelity_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
