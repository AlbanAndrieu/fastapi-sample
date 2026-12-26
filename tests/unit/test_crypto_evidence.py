"""Private CTEM report contract, no appliance or network."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
MODULE = runpy.run_path(str(ROOT / "nabla/api/crypto_evidence.py"))
NOW = datetime.now(timezone.utc)


def source():
    return {
        "schema_version": 1,
        "generated_at": NOW.isoformat(),
        "crypto": {
            "enforcement_verified": False,
            "compliance_verified": False,
            "segments": [{"id": scanner, "segment": segment, "coverage": "NOT_RUN", "key": "DO_NOT_COPY"} for scanner, segment in sorted(MODULE["SEGMENTS"])],
        },
        "controls": [{"id": "fastapi-quality", "execution": "CI_FAILED", "freshness": "STALE", "run_id": 123, "head_sha": "a" * 40, "url": "DO_NOT_COPY"}],
    }


class CryptoEvidenceTests(unittest.TestCase):
    def test_project_minimal_and_never_compliance(self):
        report = MODULE["project"](source(), NOW)
        self.assertEqual(report["status"], "REPORT_AVAILABLE")
        self.assertNotIn("DO_NOT_COPY", json.dumps(report))
        row = next(item for item in report["ci"] if item["id"] == "fastapi-quality")
        self.assertEqual(row["execution"], "CI_FAILED")
        self.assertEqual(row["freshness"], "STALE")
        self.assertEqual(row["head_sha"], "a" * 40)
        self.assertEqual(row["run_id"], 123)
        self.assertFalse(report["enforcement_verified"])

    def test_scan_findings_only_from_verified_fresh_controls(self):
        data = source()
        data["controls"].extend(
            [
                {"id": "compose-trivy", "scan_validated": True, "freshness": "FRESH", "findings": {"critical": 1, "high": 4}},
                {"id": "fastapi-zap", "scan_validated": False, "freshness": "FRESH", "findings": {"critical": 0, "high": 0}},
                {"id": "fastapi-trivy", "scan_validated": True, "freshness": "STALE", "findings": {"critical": 0, "high": 0}},
            ],
        )
        self.assertEqual(MODULE["project"](data, NOW)["scan_findings"], {"compose-trivy": {"critical": 1, "high": 4}})

    def test_indexed_counts_require_fresh_verification_separate_from_scan(self):
        data = source()
        row = {
            "id": "compose-trivy",
            "scan_validated": False,
            "freshness": "FRESH",
            "findings": {"critical": 1, "high": 4},
            "findings_verified": True,
            "findings_observed_at": NOW.isoformat(),
        }
        data["controls"].append(row)
        self.assertEqual(MODULE["project"](data, NOW)["scan_findings"], {"compose-trivy": {"critical": 1, "high": 4}})
        row["findings_observed_at"] = (NOW - timedelta(hours=25)).isoformat()
        self.assertEqual(MODULE["project"](data, NOW)["scan_findings"], {})

    def test_stale_and_duplicate_rejected(self):
        self.assertEqual(MODULE["project"](source(), NOW + timedelta(days=2))["status"], "STALE_OR_MISSING_REPORT")
        data = source()
        data["crypto"]["segments"][1] = data["crypto"]["segments"][0]
        self.assertEqual(MODULE["project"](data, NOW)["status"], "UNVERIFIED")

    def test_mount_absent_or_unsafe(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            read = MODULE["read_crypto_evidence"]
            self.assertEqual(read(path)["status"], "NOT_RUN")
            path.write_text(json.dumps(source()))
            path.chmod(0o644)
            self.assertEqual(read(path)["status"], "UNVERIFIED")
            path.chmod(0o600)
            self.assertEqual(read(path)["status"], "REPORT_AVAILABLE")
            alias = path.with_name("symlink")
            alias.symlink_to(path)
            self.assertEqual(read(alias)["status"], "UNVERIFIED")

    def test_crypto_reuses_strict_json_and_private_permission_policy(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "crypto.json"
            read = MODULE["read_crypto_evidence"]
            document = json.dumps(source())
            path.write_text(document, encoding="utf-8")
            path.chmod(0o640)
            self.assertEqual(read(path)["status"], "UNVERIFIED")
            path.chmod(0o600)
            self.assertEqual(read(path)["status"], "REPORT_AVAILABLE")
            link = path.with_name("hardlink.json")
            link.hardlink_to(path)
            self.assertEqual(read(path)["status"], "UNVERIFIED")
            link.unlink()
            path.write_text(
                document.replace('"schema_version": 1', '"schema_version": 1, "schema_version": 1'),
                encoding="utf-8",
            )
            self.assertEqual(read(path)["status"], "UNVERIFIED")
            path.write_text(document.replace('"schema_version": 1', '"schema_version": NaN'), encoding="utf-8")
            self.assertEqual(read(path)["status"], "UNVERIFIED")

    def test_route_owner_guard(self):
        policy = runpy.run_path(str(ROOT / "nabla/route_policy.py"))
        self.assertEqual(policy["route_policy_for"]("/api/homelab/crypto-evidence").visibility.value, "OWNER")
        routes = (ROOT / "nabla/api/health_routes.py").read_text()
        block = routes.split('"/api/homelab/crypto-evidence"', 1)[1].split("@app.get", 1)[0]
        self.assertIn("owner_ui_authenticated(request, get_settings())", block)
        self.assertIn("status_code=403", block)


if __name__ == "__main__":
    unittest.main()
