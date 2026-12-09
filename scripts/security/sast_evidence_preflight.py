#!/usr/bin/env python3
"""Read-only local preflight of optional SAST evidence mounts.

Run from repository root with:
    python3 -m scripts.security.sast_evidence_preflight --check

No network, secrets, report paths, imports, retries or deployment actions.
A successful structure check is NOT operational acceptance or authorization.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from nabla.api.sast_evidence import (
    correlate_sast_evidence,
    read_sast_evidence,
    read_sast_reimport_evidence,
)


def preview(baseline: dict[str, Any], receipt: dict[str, Any]) -> dict[str, Any]:
    """Return only fixed, safe status fields, never report or findings."""
    correlation = correlate_sast_evidence(baseline, receipt)
    return {
        "model": "sast-deployment-preflight-v1",
        "state": correlation["status"],
        "baseline_state": baseline["status"],
        "reimport_state": receipt["status"],
        "revision_match": correlation["revision_match"],
        "report_match": correlation["report_match"],
        "structural_correlation_only": (
            correlation["status"] == "CORRELATED_UNVERIFIED"
        ),
        "scanner_complete_verified": False,
        "runtime_verified": False,
        "deployment_authorized": False,
        "import_authorized": False,
        "closure_authorized": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", required=True)
    args = parser.parse_args()
    if not args.check:
        return 2
    result = preview(read_sast_evidence(), read_sast_reimport_evidence())
    print(json.dumps(result, sort_keys=True))
    # Code 0 permits *review* of consistent evidence, not deployment.
    return 0 if result["structural_correlation_only"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
