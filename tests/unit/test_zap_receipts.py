"""Hermetic coverage and collector handoff regressions (no scanner or LAN)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts.security import zap_minimize, zap_receipts
from scripts.security.dast_profiles import CLOUD_ORIGIN, TRUENAS_ORIGIN

ENV = {"GITHUB_SHA": "a" * 40, "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1"}
ROOT = Path(__file__).resolve().parents[2]


def raw_report(origin: str, alerts: list | None = None) -> dict:
    return {"site": [{"@name": origin, "alerts": alerts or []}]}


class ZapReceiptContract(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "parts"
        self.folder.mkdir()
        self.out = self.root / "out" / "report_json.json"
        env = patch.dict(os.environ, ENV, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def cloud(self, surface: str, report: dict, outcome: str = "success") -> int:
        raw = self.root / "raw.json"
        raw.write_text(json.dumps(report), encoding="utf-8")
        return zap_receipts.cloud_part(raw, self.folder, surface, outcome)

    def receipt(self, surface: str) -> dict:
        return json.loads((self.folder / f"{surface}.json").read_text())

    def save_receipt(self, surface: str, receipt: dict) -> None:
        (self.folder / f"{surface}.json").write_text(json.dumps(receipt), encoding="utf-8")

    def truenas(self, surface: str) -> None:
        part = self.folder / f"{surface}.min.json"
        zap_minimize.dump(zap_minimize.minimize(raw_report(TRUENAS_ORIGIN)), part)
        result = {
            "target": surface,
            "dastProfile": zap_receipts.profile_metadata("truenas"),
            "reportState": "sanitized",
            "coverageState": "report_received",
            "scanExitCode": 0,
        }
        zap_receipts.bind_part(result, part)
        self.save_receipt(surface, result)

    def complete(self) -> None:
        for surface in ("root", "api", "openapi"):
            self.truenas(surface)
        for surface in ("cloud-web", "cloud-api"):
            self.assertEqual(self.cloud(surface, raw_report(CLOUD_ORIGIN)), 0)

    def test_all_five_verified_parts_use_legacy_collector_envelope(self):
        self.complete()
        zap_receipts.verified_merge(self.folder, self.out)
        result = zap_minimize.read(self.out, zap_minimize.MAX_SAFE_BYTES)
        self.assertEqual(result, {"site": [*raw_report(TRUENAS_ORIGIN)["site"], *raw_report(CLOUD_ORIGIN)["site"]]})
        self.assertIs(self.receipt("cloud-api")["closureAuthorized"], False)

    def test_rate_limit_retains_findings_but_refuses_handoff(self):
        self.complete()
        for suffix in (".json", ".min.json"):
            (self.folder / ("cloud-api" + suffix)).unlink()
        alerts = [
            {"pluginid": "100000", "riskcode": "1", "instances": [{"evidence": "429", "uri": "private-path"}]},
            {"pluginid": "40018", "riskcode": "3", "instances": [{"evidence": "private-payload"}]},
        ]
        self.assertEqual(self.cloud("cloud-api", raw_report(CLOUD_ORIGIN.replace("https", "http"), alerts)), 3)
        receipt = self.receipt("cloud-api")
        self.assertEqual(receipt["coverageState"], "rate_limited")
        self.assertIn("40018", (self.folder / "cloud-api.min.json").read_text())
        self.assertNotIn("private", json.dumps(receipt))
        with self.assertRaises(ValueError):
            zap_receipts.verified_merge(self.folder, self.out)
        self.assertFalse(self.out.exists())

    def test_missing_surface_never_produces_collector_report(self):
        self.complete()
        (self.folder / "root.json").unlink()
        with self.assertRaises(OSError):
            zap_receipts.verified_merge(self.folder, self.out)
        self.assertFalse(self.out.exists())

    def test_tampered_part_digest_fails(self):
        self.complete()
        part = self.folder / "root.min.json"
        part.write_text(part.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            zap_receipts.verified_merge(self.folder, self.out)

    def test_internal_scope_or_wrong_attempt_never_accepted(self):
        self.complete()
        original = self.receipt("root")
        for changed in (
            {"dastProfile": {"profile": "internal"}},
            {"runIdentity": {"sha": "a" * 40, "runId": "123", "attempt": "2"}},
            {"closureAuthorized": True},
            {"scanExitCode": 1},
            {"coverageState": "unknown"},
        ):
            with self.subTest(changed=changed):
                self.save_receipt("root", original | changed)
                with self.assertRaises(ValueError):
                    zap_receipts.verified_merge(self.folder, self.out)
                self.assertFalse(self.out.exists())

    def test_cloud_action_failure_is_incomplete_even_with_report(self):
        self.assertEqual(self.cloud("cloud-web", raw_report(CLOUD_ORIGIN), "failure"), 3)
        self.assertEqual(self.receipt("cloud-web")["coverageState"], "incomplete")

    def test_cross_origin_rejected_instead_of_polluting_engagement(self):
        report = {"site": [*raw_report(CLOUD_ORIGIN)["site"], *raw_report(TRUENAS_ORIGIN)["site"]]}
        self.assertEqual(self.cloud("cloud-web", report), 3)
        self.assertFalse((self.folder / "cloud-web.min.json").exists())
        self.assertEqual(self.receipt("cloud-web")["coverageState"], "unknown")

    def test_invalid_identity_not_promoted(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.cloud("cloud-web", raw_report(CLOUD_ORIGIN)), 3)
        self.assertIsNone(self.receipt("cloud-web")["runIdentity"])

    def test_workflow_gates_collector_and_publishes_separate_receipts(self):
        jobs = yaml.safe_load((ROOT / ".github/workflows/security-zap.yml").read_text())["jobs"]
        cloud = jobs["dast_cloud"]["steps"]
        for step_id in ("receipt_cloud_web", "receipt_cloud_api"):
            step = next(step for step in cloud if step.get("id") == step_id)
            self.assertIn("zap_receipts.py cloud-part", step["run"])
            self.assertTrue(step["continue-on-error"])
        gate = next(step for step in jobs["defectdojo_report"]["steps"] if step["name"] == "Merge and validate collector report")
        self.assertIn("merge-verified", gate["run"])
        self.assertIn('"${TRUENAS_RESULT}" != success', gate["run"])
        self.assertIn('"${CLOUD_RESULT}" != success', gate["run"])
        upload = jobs["defectdojo_report"]["steps"][-1]
        self.assertEqual(upload["with"]["path"], "zap-defectdojo/report_json.json")


if __name__ == "__main__":
    unittest.main()
