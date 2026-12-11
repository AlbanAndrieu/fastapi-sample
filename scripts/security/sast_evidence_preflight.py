"""Read-only local preflight of optional SAST evidence mounts.

Invoke from repository root with --check and all five independently reviewed
expected values. A successful equality check is NOT operational acceptance,
scanner provenance, import permission or a deployment authorization.
No network, secrets, report paths, imports, retries or deployment actions.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from nabla.api.sast_evidence import (
    SOURCE,
    _read_private_json,
    correlate_sast_evidence,
    read_sast_evidence,
    read_sast_reimport_evidence,
)

PIN_FIELDS = frozenset(
    {
        "revision",
        "native_report_sha256",
        "baseline_sha256",
        "catalog_revision",
        "test_id",
    }
)


def _valid_pins(pins: dict[str, object]) -> bool:
    """Fail closed on malformed expected values without echoing them."""
    return (
        set(pins) == PIN_FIELDS
        and isinstance(pins["revision"], str)
        and re.fullmatch(r"[a-f0-9]{40}", pins["revision"]) is not None
        and isinstance(pins["native_report_sha256"], str)
        and re.fullmatch(r"[a-f0-9]{64}", pins["native_report_sha256"]) is not None
        and isinstance(pins["baseline_sha256"], str)
        and re.fullmatch(r"[a-f0-9]{64}", pins["baseline_sha256"]) is not None
        and isinstance(pins["catalog_revision"], str)
        and re.fullmatch(r"sha256:[a-f0-9]{64}", pins["catalog_revision"]) is not None
        and type(pins["test_id"]) is int
        and 0 < pins["test_id"] <= 2**63 - 1
    )


def read_approved_pins(path: Path) -> dict[str, object] | None:
    """Read an independently reviewed private pin file without echoing it.

    The expectations must live outside the untrusted SAST evidence mount.
    This checks storage hygiene, not the authenticity of operator approval.
    """
    if path == SOURCE or path.is_relative_to(SOURCE.parent):
        return None
    try:
        data, _digest = _read_private_json(path, 8192)
    except (OSError, ValueError, UnicodeError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def preview(
    baseline: dict[str, Any],
    receipt: dict[str, Any],
    *,
    pins: dict[str, object] | None = None,
    pin_read_error: bool = False,
) -> dict[str, Any]:
    """Output only fixed statuses and booleans, never report details or pins."""
    correlation = correlate_sast_evidence(baseline, receipt)
    state = correlation["status"]
    matched = False
    if state == "CORRELATED_UNVERIFIED":
        if pin_read_error:
            state = "PINS_UNVERIFIED"
        elif pins is None:
            state = "PINS_REQUIRED"
        elif set(pins) != PIN_FIELDS or any(v is None for v in pins.values()):
            state = "PINS_INCOMPLETE"
        elif not _valid_pins(pins):
            state = "PINS_INVALID"
        else:
            matched = all((
                pins["revision"] == baseline.get("after_revision"),
                pins["revision"] == receipt.get("revision"),
                pins["native_report_sha256"] == baseline.get("native_report_sha256"),
                pins["native_report_sha256"] == receipt.get("report_sha256"),
                pins["baseline_sha256"] == baseline.get("baseline_sha256"),
                pins["catalog_revision"] == receipt.get("catalogRevision"),
                pins["test_id"] == receipt.get("test_id"),
            ))
            if not matched:
                state = "PIN_MISMATCH"
    return {
        "model": "sast-deployment-preflight-v1",
        "state": state,
        "correlation_state": correlation["status"],
        "baseline_state": baseline["status"],
        "reimport_state": receipt["status"],
        "revision_match": correlation["revision_match"],
        "report_match": correlation["report_match"],
        "structural_correlation_only": correlation["status"] == "CORRELATED_UNVERIFIED",
        "pins_supplied": pins is not None,
        "pins_match": matched,
        "scanner_complete_verified": False,
        "runtime_verified": False,
        "deployment_authorized": False,
        "import_authorized": False,
        "closure_authorized": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", required=True)
    parser.add_argument("--approved-pins-file")
    parser.add_argument("--expect-revision")
    parser.add_argument("--expect-native-report-sha256")
    parser.add_argument("--expect-baseline-sha256")
    parser.add_argument("--expect-catalog-revision")
    parser.add_argument("--expect-test-id", type=int)
    args = parser.parse_args()
    values = {
        "revision": args.expect_revision,
        "native_report_sha256": args.expect_native_report_sha256,
        "baseline_sha256": args.expect_baseline_sha256,
        "catalog_revision": args.expect_catalog_revision,
        "test_id": args.expect_test_id,
    }
    pin_read_error = False
    if args.approved_pins_file is not None:
        if any(value is not None for value in values.values()):
            parser.error("--approved-pins-file cannot be mixed with --expect-*")
        pins = read_approved_pins(Path(args.approved_pins_file))
        pin_read_error = pins is None
    else:
        pins = values if any(v is not None for v in values.values()) else None
    result = preview(
        read_sast_evidence(),
        read_sast_reimport_evidence(),
        pins=pins,
        pin_read_error=pin_read_error,
    )
    print(json.dumps(result, sort_keys=True))
    # Code 0 permits manual review of a fully pinned *declared* correlation.
    return 0 if result["pins_match"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
