#!/usr/bin/env python3
"""Read private native Strix evidence without launching scans or sending data."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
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


def _require_completed_run(record: bytes) -> None:
    """Refuse un run Strix inachevé avant de lire le SARIF."""
    run_record = json.loads(record)
    if (
        not isinstance(run_record, dict)
        or run_record.get("status") != "completed"
        or not run_record.get("end_time")
        or not isinstance(run_record.get("scan_results"), dict)
        or run_record["scan_results"].get("scan_completed") is not True
    ):
        raise ValueError("Strix run is not complete")


def _strix_run(sarif: bytes) -> dict:
    """Retourne l'unique run Strix natif dont toutes les invocations ont abouti."""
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
    return run


def _result_severity(result: dict) -> str:
    """Sévérité normalisée d'un résultat « fail » ; refuse toute valeur inconnue."""
    properties = result.get("properties")
    strix = properties.get("strix") if isinstance(properties, dict) else None
    severity = strix.get("severity") if isinstance(strix, dict) else None
    if severity == "informational":
        severity = "info"
    if severity not in SEVERITIES:
        raise ValueError("unknown Strix severity")
    return severity


def summarize(record: bytes, sarif: bytes) -> dict:
    """Reject incomplete evidence; only emit counts and hashes, never raw findings."""
    _require_completed_run(record)
    results = _strix_run(sarif).get("results")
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
        elif kind == "fail":
            counts[_result_severity(result)] += 1
        else:
            raise ValueError("unknown Strix result kind")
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


def export_findings(record: bytes, sarif: bytes, *, run_sha256: str, sarif_sha256: str) -> dict:
    """Derive minimal, unverified DAST findings from independently reviewed evidence."""
    summary = summarize(record, sarif)
    if summary["run_record_sha256"] != run_sha256 or summary["sarif_sha256"] != sarif_sha256:
        raise ValueError("reviewed evidence digest mismatch")
    findings = []
    seen = set()
    for result in _strix_run(sarif)["results"]:
        if result.get("kind", "fail") != "fail":
            continue
        fingerprints = result.get("partialFingerprints")
        fingerprint = fingerprints.get("primaryLocationLineHash") if isinstance(fingerprints, dict) else None
        if not isinstance(fingerprint, str) or not re.fullmatch(r"[a-f0-9]{64}", fingerprint) or fingerprint in seen:
            raise ValueError("missing, invalid or duplicate finding fingerprint")
        seen.add(fingerprint)
        rule = result.get("ruleId")
        if not isinstance(rule, str) or not re.fullmatch(r"CWE-[1-9][0-9]{0,5}|CVE-[0-9]{4}-[0-9]{4,10}", rule):
            rule = "UNCLASSIFIED"
        identity = f"strix-{fingerprint}"
        findings.append(
            {
                "title": f"Strix DAST {rule} ({identity})",
                "description": "Unverified Strix finding; review the private native SARIF before remediation.",
                "severity": _result_severity(result).title(),
                "unique_id_from_tool": identity,
                "active": True,
                "verified": False,
                "static_finding": False,
                "dynamic_finding": True,
            },
        )
    if not 0 < len(findings) <= 1000:
        raise ValueError("no actionable findings or finding limit exceeded")
    return {
        "name": "Nabla FastAPI Strix DAST",
        "type": "Strix DAST",
        "findings": sorted(findings, key=lambda row: row["unique_id_from_tool"]),
    }


def write_reviewed_export(folder: Path, *, run_sha256: str, sarif_sha256: str) -> str:
    """Write a new private export only; return its digest, never the findings."""
    private_dir(folder)
    if folder.resolve() != folder:
        raise ValueError("run directory must be absolute and canonical")
    record = private_file(folder / "run.json", max_size=MAX_REPORT_BYTES)
    sarif = private_file(folder / "findings.sarif", max_size=MAX_REPORT_BYTES)
    report = export_findings(record, sarif, run_sha256=run_sha256, sarif_sha256=sarif_sha256)
    content = (json.dumps(report, sort_keys=True) + "\n").encode()
    fd = os.open(folder / "defectdojo-strix.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(content)
    return hashlib.sha256(content).hexdigest()


def read_summary(folder: Path) -> dict:
    private_dir(folder)
    record = private_file(folder / "run.json", max_size=MAX_REPORT_BYTES)
    sarif = private_file(folder / "findings.sarif", max_size=MAX_REPORT_BYTES)
    return summarize(record, sarif)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--export-reviewed", action="store_true")
    parser.add_argument("--approved-run-sha256")
    parser.add_argument("--approved-sarif-sha256")
    args = parser.parse_args()
    try:
        if args.export_reviewed:
            digest = write_reviewed_export(
                args.run_dir,
                run_sha256=args.approved_run_sha256 or "",
                sarif_sha256=args.approved_sarif_sha256 or "",
            )
            print(json.dumps({"export_sha256": digest, "state": "needs_import_review"}, sort_keys=True))
            return 0
        summary = read_summary(args.run_dir)
    except (OSError, ValueError, TypeError):
        # Do not log paths, native report fields, JSON contents or PoCs.
        print("Strix evidence rejected; verify private files and completeness", file=sys.stderr)
        return 2
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
