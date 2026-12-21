#!/usr/bin/env python3
"""Read private native Strix evidence without launching scans or sending data."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

try:
    from scripts.security.import_defectdojo import private_dir, private_file
    from scripts.security.report_contract import MAX_REPORT_BYTES
except ModuleNotFoundError:  # direct script invocation
    from import_defectdojo import private_dir, private_file
    from report_contract import MAX_REPORT_BYTES

SEVERITIES = ("critical", "high", "medium", "low", "info")
COVERAGE_KINDS = ("pass", "notApplicable", "open")


def summarize(record: bytes, sarif: bytes) -> dict:
    """Reject incomplete evidence; only emit counts and hashes, never raw findings."""
    run_record = json.loads(record)
    if (
        not isinstance(run_record, dict)
        or run_record.get("status") != "completed"
        or not run_record.get("end_time")
        or not isinstance(run_record.get("scan_results"), dict)
        or run_record["scan_results"].get("scan_completed") is not True
    ):
        raise ValueError("Strix run is not complete")
    document = json.loads(sarif)
    if not isinstance(document, dict) or document.get("version") != "2.1.0":
        raise ValueError("expected native SARIF 2.1.0")
    runs = document.get("runs")
    if not isinstance(runs, list) or len(runs) != 1 or not isinstance(runs[0], dict):
        raise ValueError("expected exactly one Strix run")
    run = runs[0]
    tool = run.get("tool")
    driver = tool.get("driver") if isinstance(tool, dict) else None
    if not isinstance(driver, dict) or driver.get("name") != "Strix":
        raise ValueError("expected Strix native SARIF")
    invocations = run.get("invocations")
    if (
        not isinstance(invocations, list)
        or not invocations
        or any(not isinstance(invocation, dict) or invocation.get("executionSuccessful") is not True for invocation in invocations)
    ):
        raise ValueError("missing or incomplete Strix coverage")
    counts, coverage = _count_results(run.get("results"))
    return {
        "schema_version": 1,
        "project": "fastapi-sample",
        "scanner": "strix",
        "state": "needs_review",
        "sarif_sha256": hashlib.sha256(sarif).hexdigest(),
        "run_record_sha256": hashlib.sha256(record).hexdigest(),
        "findings": counts,
        "coverage": coverage,
    }


def _count_results(results: object) -> tuple[dict[str, int], dict[str, int]]:
    """Séparer les vulnérabilités de la couverture sans exposer leur contenu."""
    if not isinstance(results, list):
        raise ValueError("missing Strix results")
    counts = dict.fromkeys(SEVERITIES, 0)
    coverage = dict.fromkeys(COVERAGE_KINDS, 0)
    for result in results:
        if not isinstance(result, dict):
            raise ValueError("invalid Strix result")
        kind = result.get("kind", "fail")
        if kind in COVERAGE_KINDS:
            coverage[kind] += 1
            continue
        if kind != "fail":
            raise ValueError("unknown Strix result kind")
        properties = result.get("properties")
        strix = properties.get("strix") if isinstance(properties, dict) else None
        severity = strix.get("severity") if isinstance(strix, dict) else None
        if severity == "informational":
            severity = "info"
        if severity not in SEVERITIES:
            raise ValueError("unknown Strix severity")
        counts[severity] += 1
    return counts, coverage


def read_summary(folder: Path) -> dict:
    private_dir(folder)
    record = private_file(folder / "run.json", max_size=MAX_REPORT_BYTES)
    sarif = private_file(folder / "findings.sarif", max_size=MAX_REPORT_BYTES)
    return summarize(record, sarif)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        summary = read_summary(args.run_dir)
    except (OSError, ValueError, TypeError):
        # Do not log paths, native report fields, JSON contents or PoCs.
        print("Strix evidence rejected; verify private files and completeness", file=sys.stderr)
        return 2
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
