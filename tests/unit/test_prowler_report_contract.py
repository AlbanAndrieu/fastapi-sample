"""Pure Prowler validation is shared without importing the LAN transport."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.security import import_defectdojo, report_contract


def test_native_prowler_contract_is_shared() -> None:
    assert import_defectdojo.validate_prowler is report_contract.validate_prowler
    assert import_defectdojo.MAX_REPORT_BYTES == report_contract.MAX_REPORT_BYTES
    record = {
        "cloud": {"provider": "github"},
        "finding_info": {"uid": "synthetic"},
        "message": "synthetic",
    }
    evidence = [
        {**record, "status_code": status}
        for status in ("PASS", "FAIL", "MANUAL", "MUTED")
    ]
    assert report_contract.validate_prowler(json.dumps(evidence).encode()) == 1
    for bad in (
        [],
        [{**record, "status_code": "UNKNOWN"}],
        [{**record, "status_code": "PASS", "cloud": {"provider": "aws"}}],
        [{**record, "status_code": "PASS", "message": None}],
    ):
        with pytest.raises(ValueError):
            report_contract.validate_prowler(json.dumps(bad).encode())


def test_prowler_producer_no_longer_imports_transport() -> None:
    root = Path(__file__).resolve().parents[2]
    producer = (root / "scripts/security/run_prowler_github.py").read_text()
    assert "import_defectdojo" not in producer
    assert "from report_contract import MAX_REPORT_BYTES, validate_prowler" in producer
