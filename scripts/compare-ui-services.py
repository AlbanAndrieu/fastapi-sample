#!/usr/bin/env python3
"""Compare two saved `GET /api/ui/services` snapshots (Cloud vs TrueNAS) offline.

H05 reception helper: no network I/O. Checks that the five states add up to the
service rows, then lists the services whose presence or state differ so that
each gap can be explained (lifecycle, visibility, probe, revision).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

STATES = ("ok", "warn", "fail", "unknown", "scheduled")
MAX_BYTES = 5 * 1024 * 1024


def load_snapshot(path: Path) -> dict[str, Any]:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name}: file exceeds size limit")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("services"), list):
        raise ValueError(f"{path.name}: missing 'services' list")
    return data


def summarize(data: dict[str, Any]) -> dict[str, Any]:
    rows = data["services"]
    counts = Counter(str(row.get("state")) for row in rows if isinstance(row, dict))
    unexpected = sorted(set(counts) - set(STATES))
    total = len(rows)
    return {
        "boardState": data.get("boardState"),
        "catalogRevision": data.get("catalogRevision"),
        "total": total,
        "states": {state: counts.get(state, 0) for state in STATES},
        "sum_matches": not unexpected and sum(counts.get(s, 0) for s in STATES) == total,
        "unexpected_states": unexpected,
    }


def compare(cloud: dict[str, Any], truenas: dict[str, Any]) -> dict[str, Any]:
    c_states = {row["name"]: row["state"] for row in cloud["services"]}
    t_states = {row["name"]: row["state"] for row in truenas["services"]}
    return {
        "same_revision": cloud.get("catalogRevision") == truenas.get("catalogRevision"),
        "only_cloud": sorted(set(c_states) - set(t_states)),
        "only_truenas": sorted(set(t_states) - set(c_states)),
        "state_diff": {
            name: {"cloud": c_states[name], "truenas": t_states[name]}
            for name in sorted(set(c_states) & set(t_states))
            if c_states[name] != t_states[name]
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cloud", type=Path)
    parser.add_argument("truenas", type=Path)
    args = parser.parse_args(argv)
    try:
        cloud, truenas = load_snapshot(args.cloud), load_snapshot(args.truenas)
        report = {"cloud": summarize(cloud), "truenas": summarize(truenas), "diff": compare(cloud, truenas)}
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERREUR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, ensure_ascii=False))
    ok = report["cloud"]["sum_matches"] and report["truenas"]["sum_matches"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
