"""Pure Prowler validation is shared without importing the LAN transport."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.security import import_defectdojo, report_contract, run_prowler_github


def test_native_prowler_contract_is_shared() -> None:
    assert import_defectdojo.validate_prowler is report_contract.validate_prowler
    assert import_defectdojo.MAX_REPORT_BYTES == report_contract.MAX_REPORT_BYTES
    record = {
        "cloud": {"provider": "github"},
        "finding_info": {"uid": "synthetic"},
        "message": "synthetic",
    }
    evidence = [{**record, "status_code": status} for status in ("PASS", "FAIL", "MANUAL", "MUTED")]
    assert report_contract.validate_prowler(json.dumps(evidence).encode()) == 1
    for bad in (
        [],
        [{**record, "status_code": "UNKNOWN"}],
        [{**record, "status_code": "PASS", "cloud": {"provider": "aws"}}],
        [{**record, "status_code": "PASS", "message": None}],
    ):
        with pytest.raises(ValueError):
            report_contract.validate_prowler(json.dumps(bad).encode())



def test_prowler_report_loader_preserves_fail_closed_private_evidence(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="missing or ambiguous"):
        run_prowler_github._load_validated_report(tmp_path, 0)

    raw = tmp_path / "prowler-github-raw.json"
    payload = json.dumps(
        [{
            "cloud": {"provider": "github"},
            "status_code": "PASS",
            "finding_info": {"uid": "synthetic"},
            "message": "synthetic",
        }]
    ).encode()
    raw.write_bytes(payload)

    with pytest.raises(RuntimeError, match="inconsistent"):
        run_prowler_github._load_validated_report(tmp_path, 3)
    assert raw.exists()

    target, content, failed = run_prowler_github._load_validated_report(tmp_path, 0)
    assert target == tmp_path / "prowler-github.json"
    assert content == payload
    assert failed == 0
    assert not raw.exists()
    assert target.stat().st_mode & 0o077 == 0

    (tmp_path / "prowler-github-second.json").write_bytes(payload)
    with pytest.raises(RuntimeError, match="missing or ambiguous"):
        run_prowler_github._load_validated_report(tmp_path, 0)

def test_prowler_producer_no_longer_imports_transport() -> None:
    root = Path(__file__).resolve().parents[2]
    producer = (root / "scripts/security/run_prowler_github.py").read_text()
    assert "import_defectdojo" not in producer
    assert "from report_contract import MAX_REPORT_BYTES, validate_prowler" in producer
