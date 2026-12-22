"""Native Strix SARIF evidence contract (synthetic fixtures only)."""

import hashlib
import json
from pathlib import Path

import pytest

from scripts.security.strix_report import export_findings, read_summary, summarize, write_reviewed_export


def evidence():
    record = {"status": "completed", "end_time": "2026-12-21T00:00:00Z", "scan_results": {"scan_completed": True}}
    run = {
        "tool": {"driver": {"name": "Strix"}},
        "invocations": [{"executionSuccessful": True}],
        "results": [
            {
                "message": {"text": "synthetic sensitive report text"},
                "level": "error",
                "properties": {"strix": {"severity": "critical"}},
            },
            {"kind": "pass"},
            {"kind": "open"},
        ],
    }
    return record, {"version": "2.1.0", "runs": [run]}


def encoded(record, sarif):
    return json.dumps(record).encode(), json.dumps(sarif).encode()


def test_completed_run_counts_findings_not_coverage():
    result = summarize(*encoded(*evidence()))
    assert result["state"] == "needs_review"
    assert result["findings"] == {"critical": 1, "high": 0, "medium": 0, "low": 0, "info": 0}
    assert result["coverage"] == {"pass": 1, "notApplicable": 0, "open": 1}
    assert len(result["sarif_sha256"]) == 64
    assert "sensitive" not in json.dumps(result)


@pytest.mark.parametrize("status", ["running", "failed", "interrupted"])
def test_incomplete_run_rejected(status):
    record, sarif = evidence()
    record["status"] = status
    with pytest.raises(ValueError, match="not complete"):
        summarize(*encoded(record, sarif))


def test_missing_or_failed_invocation_and_foreign_scanner_rejected():
    record, sarif = evidence()
    run = sarif["runs"][0]
    run["invocations"] = []
    with pytest.raises(ValueError, match="coverage"):
        summarize(*encoded(record, sarif))
    run["invocations"] = [{"executionSuccessful": False}]
    with pytest.raises(ValueError, match="coverage"):
        summarize(*encoded(record, sarif))
    run["tool"]["driver"]["name"] = "Other"
    with pytest.raises(ValueError, match="native SARIF"):
        summarize(*encoded(record, sarif))


def test_private_files_only(tmp_path: Path):
    tmp_path.chmod(0o700)
    for name, content in zip(("run.json", "findings.sarif"), encoded(*evidence()), strict=True):
        file = tmp_path / name
        file.write_bytes(content)
        file.chmod(0o600)
    assert read_summary(tmp_path)["findings"]["critical"] == 1
    (tmp_path / "findings.sarif").chmod(0o644)
    with pytest.raises(ValueError, match="private regular"):
        read_summary(tmp_path)


@pytest.mark.parametrize(
    ("results", "error"),
    [
        (None, "missing Strix results"),
        ([None], "invalid Strix result"),
        ([{"kind": "unexpected"}], "unknown Strix result kind"),
        ([{"properties": {"strix": {"severity": "unexpected"}}}], "unknown Strix severity"),
        ([{"properties": []}], "unknown Strix severity"),
    ],
)
def test_malformed_results_rejected(results, error):
    record, report = evidence()
    report["runs"][0]["results"] = results
    with pytest.raises(ValueError, match=error):
        summarize(*encoded(record, report))


def test_informational_and_not_applicable_are_counted_separately():
    record, report = evidence()
    report["runs"][0]["results"] = [
        {"properties": {"strix": {"severity": "informational"}}},
        {"kind": "notApplicable"},
    ]
    summary = summarize(*encoded(record, report))
    assert summary["findings"]["info"] == 1
    assert sum(summary["findings"].values()) == 1
    assert summary["coverage"]["notApplicable"] == 1
    assert summary["state"] == "needs_review"


def test_empty_findings_are_not_an_acceptance():
    record, report = evidence()
    report["runs"][0]["results"] = []
    summary = summarize(*encoded(record, report))
    assert not any(summary["findings"].values())
    assert summary["state"] == "needs_review"


def reviewed_evidence():
    record, report = evidence()
    result = report["runs"][0]["results"][0]
    result["ruleId"] = "CWE-79"
    result["partialFingerprints"] = {"primaryLocationLineHash": "a" * 64}
    return record, report


def export(record, report):
    raw_record, raw_sarif = encoded(record, report)
    return export_findings(
        raw_record,
        raw_sarif,
        run_sha256=hashlib.sha256(raw_record).hexdigest(),
        sarif_sha256=hashlib.sha256(raw_sarif).hexdigest(),
    )


def test_reviewed_export_is_minimal_and_dynamic():
    record, report = reviewed_evidence()
    first = export(record, report)
    row = first["findings"][0]
    assert len(first["findings"]) == 1
    assert row["static_finding"] is False
    assert row["dynamic_finding"] is True
    assert row["verified"] is False
    assert row["severity"] == "Critical"
    assert row["unique_id_from_tool"] == "strix-" + "a" * 64
    report["runs"][0]["results"][0]["message"] = {"text": "later private description"}
    assert export(record, report) == first
    assert "sensitive" not in json.dumps(first)


@pytest.mark.parametrize("change", ["duplicate", "missing", "empty", "wrong_hash", "incomplete"])
def test_export_rejects_unreviewable_reports(change):
    record, report = reviewed_evidence()
    rows = report["runs"][0]["results"]
    if change == "duplicate":
        rows.append(rows[0])
    elif change == "missing":
        rows[0].pop("partialFingerprints")
    elif change == "empty":
        rows.pop(0)
    elif change == "incomplete":
        record["status"] = "failed"
    if change == "wrong_hash":
        with pytest.raises(ValueError, match="digest mismatch"):
            export_findings(*encoded(record, report), run_sha256="wrong", sarif_sha256="wrong")
    else:
        with pytest.raises(ValueError):
            export(record, report)


def test_export_exclusive_private_file(tmp_path):
    tmp_path.chmod(0o700)
    record, sarif = encoded(*reviewed_evidence())
    for name, content in (("run.json", record), ("findings.sarif", sarif)):
        target = tmp_path / name
        target.write_bytes(content)
        target.chmod(0o600)
    kwargs = {"run_sha256": hashlib.sha256(record).hexdigest(), "sarif_sha256": hashlib.sha256(sarif).hexdigest()}
    digest = write_reviewed_export(tmp_path, **kwargs)
    output = tmp_path / "defectdojo-strix.json"
    assert output.stat().st_mode & 0o777 == 0o600
    assert hashlib.sha256(output.read_bytes()).hexdigest() == digest
    with pytest.raises(FileExistsError):
        write_reviewed_export(tmp_path, **kwargs)
