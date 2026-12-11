"""Offline preflight remains fail-closed and never authorizes deployment."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.security import sast_evidence_preflight as preflight
from tests.unit.test_sast_correlation import snapshots


def expected_pins(baseline, receipt):
    return {
        "revision": baseline["after_revision"],
        "native_report_sha256": baseline["native_report_sha256"],
        "baseline_sha256": baseline["baseline_sha256"],
        "catalog_revision": receipt["catalogRevision"],
        "test_id": receipt["test_id"],
    }


def cli_pins(pins):
    return [
        "--expect-revision", pins["revision"],
        "--expect-native-report-sha256", pins["native_report_sha256"],
        "--expect-baseline-sha256", pins["baseline_sha256"],
        "--expect-catalog-revision", pins["catalog_revision"],
        "--expect-test-id", str(pins["test_id"]),
    ]


def run_cli(baseline, receipt, args):
    with (
        patch.object(preflight, "read_sast_evidence", return_value=baseline),
        patch.object(preflight, "read_sast_reimport_evidence", return_value=receipt),
        patch.object(sys, "argv", ["preflight", "--check", *args]),
        contextlib.redirect_stdout(io.StringIO()) as output,
    ):
        code = preflight.main()
    return code, json.loads(output.getvalue())


class SastEvidencePreflightTests(unittest.TestCase):
    def test_preview_requires_independent_pins_even_for_matching_reports(self):
        baseline, receipt, _ = snapshots()
        view = preflight.preview(baseline, receipt)
        self.assertEqual(view["state"], "PINS_REQUIRED")
        self.assertEqual(view["correlation_state"], "CORRELATED_UNVERIFIED")
        self.assertTrue(view["structural_correlation_only"])
        self.assertFalse(view["pins_supplied"])
        self.assertFalse(view["pins_match"])
        for flag in (
            "deployment_authorized",
            "scanner_complete_verified",
            "runtime_verified",
            "import_authorized",
            "closure_authorized",
        ):
            self.assertFalse(view[flag])
        encoded = json.dumps(view)
        self.assertNotIn("catalogRevision", encoded)
        self.assertNotIn("report_sha256", encoded)
        self.assertNotIn("after_revision", encoded)

    def test_main_fails_closed_without_a_receipt(self):
        baseline, _, _ = snapshots()
        code, result = run_cli(baseline, {"status": "NOT_RUN"}, [])
        self.assertEqual(code, 2)
        self.assertEqual(result["state"], "NOT_RUN")
        self.assertFalse(result["deployment_authorized"])

    def test_main_without_operator_pins_is_not_a_success(self):
        baseline, receipt, _ = snapshots()
        code, result = run_cli(baseline, receipt, [])
        self.assertEqual(code, 2)
        self.assertEqual(result["state"], "PINS_REQUIRED")
        self.assertFalse(result["pins_match"])

    def test_main_returns_reviewable_only_for_matching_expected_values(self):
        baseline, receipt, _ = snapshots()
        pins = expected_pins(baseline, receipt)
        code, result = run_cli(baseline, receipt, cli_pins(pins))
        self.assertEqual(code, 0)
        self.assertEqual(result["state"], "CORRELATED_UNVERIFIED")
        self.assertTrue(result["pins_match"])
        self.assertTrue(result["pins_supplied"])
        self.assertFalse(result["deployment_authorized"])
        self.assertFalse(result["scanner_complete_verified"])
        data = json.dumps(result)
        for value in (pins["revision"], pins["native_report_sha256"]):
            self.assertNotIn(value, data)

    def test_partial_or_malformed_pins_block_readiness(self):
        baseline, receipt, _ = snapshots()
        code, result = run_cli(
            baseline, receipt, ["--expect-revision", baseline["after_revision"]]
        )
        self.assertEqual(code, 2)
        self.assertEqual(result["state"], "PINS_INCOMPLETE")
        self.assertFalse(result["pins_match"])
        pins = expected_pins(baseline, receipt)
        for field, invalid in (
            ("test_id", True),
            ("revision", "invalid"),
            ("catalog_revision", "sha256:not-hex"),
            ("native_report_sha256", "NOT_A_SHA"),
        ):
            invalid_pins = {**pins, field: invalid}
            view = preflight.preview(baseline, receipt, pins=invalid_pins)
            self.assertEqual(view["state"], "PINS_INVALID", field)
            self.assertFalse(view["pins_match"])

    def test_any_mismatching_expected_value_rejects_pair(self):
        baseline, receipt, _ = snapshots()
        pins = expected_pins(baseline, receipt)
        for field, other in (
            ("revision", "f" * 40),
            ("native_report_sha256", "f" * 64),
            ("baseline_sha256", "f" * 64),
            ("catalog_revision", "sha256:" + "f" * 64),
            ("test_id", 9),
        ):
            changed = {**pins, field: other}
            code, result = run_cli(baseline, receipt, cli_pins(changed))
            self.assertEqual(code, 2, field)
            self.assertEqual(result["state"], "PIN_MISMATCH", field)
            self.assertFalse(result["pins_match"])

    def test_private_approved_pin_file_accepts_independent_expected_values(self):
        baseline, receipt, _ = snapshots()
        pins = expected_pins(baseline, receipt)
        with tempfile.TemporaryDirectory() as folder:
            approved = Path(folder) / "approved-pins.json"
            approved.write_text(json.dumps(pins), encoding="utf-8")
            approved.chmod(0o600)
            code, result = run_cli(
                baseline, receipt, ["--approved-pins-file", str(approved)]
            )
        self.assertEqual(code, 0)
        self.assertTrue(result["pins_match"])
        self.assertFalse(result["deployment_authorized"])
        self.assertNotIn(pins["revision"], json.dumps(result))
        self.assertNotIn(pins["baseline_sha256"], json.dumps(result))

    def test_private_approved_pin_file_rejects_bad_permissions_and_symlinks(self):
        baseline, receipt, _ = snapshots()
        pins = expected_pins(baseline, receipt)
        with tempfile.TemporaryDirectory() as folder:
            approved = Path(folder) / "approved-pins.json"
            approved.write_text(json.dumps(pins), encoding="utf-8")
            approved.chmod(0o644)
            code, result = run_cli(
                baseline, receipt, ["--approved-pins-file", str(approved)]
            )
            self.assertEqual(code, 2)
            self.assertEqual(result["state"], "PINS_UNVERIFIED")
            approved.chmod(0o600)
            link = Path(folder) / "link.json"
            link.symlink_to(approved)
            code, result = run_cli(
                baseline, receipt, ["--approved-pins-file", str(link)]
            )
            self.assertEqual(code, 2)
            self.assertEqual(result["state"], "PINS_UNVERIFIED")

    def test_private_approved_pin_file_rejects_stale_and_duplicate_json(self):
        baseline, receipt, _ = snapshots()
        with tempfile.TemporaryDirectory() as folder:
            approved = Path(folder) / "approved-pins.json"
            approved.write_text(
                json.dumps(expected_pins(baseline, receipt)), encoding="utf-8"
            )
            approved.chmod(0o600)
            os.utime(approved, (1, 1))
            code, result = run_cli(
                baseline, receipt, ["--approved-pins-file", str(approved)]
            )
            self.assertEqual(code, 2)
            self.assertEqual(result["state"], "PINS_UNVERIFIED")
            approved.write_text(
                '{"revision":"a","revision":"b"}', encoding="utf-8"
            )
            code, result = run_cli(
                baseline, receipt, ["--approved-pins-file", str(approved)]
            )
            self.assertEqual(code, 2)
            self.assertEqual(result["state"], "PINS_UNVERIFIED")

    def test_private_approved_pin_file_cannot_share_evidence_mount(self):
        with tempfile.TemporaryDirectory() as folder:
            mount = Path(folder) / "evidence"
            mount.mkdir(mode=0o700)
            approved = mount / "approved-pins.json"
            approved.write_text("{}", encoding="utf-8")
            approved.chmod(0o600)
            with patch.object(preflight, "SOURCE", mount / "baseline.sarif"):
                self.assertIsNone(preflight.read_approved_pins(approved))

    def test_missing_approved_pin_file_does_not_disclose_path(self):
        baseline, receipt, _ = snapshots()
        with tempfile.TemporaryDirectory() as folder:
            private = str(Path(folder) / "missing-secret.json")
            code, result = run_cli(
                baseline, receipt, ["--approved-pins-file", private]
            )
            self.assertEqual(code, 2)
            self.assertEqual(result["state"], "PINS_UNVERIFIED")
            self.assertNotIn(private, json.dumps(result))

    def test_approved_pin_file_excludes_explicit_cli_pins(self):
        baseline, receipt, _ = snapshots()
        pins = expected_pins(baseline, receipt)
        with tempfile.TemporaryDirectory() as folder:
            approved = Path(folder) / "approved-pins.json"
            approved.write_text(json.dumps(pins), encoding="utf-8")
            approved.chmod(0o600)
            arguments = [
                "preflight",
                "--check",
                "--approved-pins-file",
                str(approved),
                "--expect-revision",
                pins["revision"],
            ]
            with (
                patch.object(sys, "argv", arguments),
                contextlib.redirect_stderr(io.StringIO()) as stderr,
            ):
                with self.assertRaises(SystemExit) as error:
                    preflight.main()
        self.assertEqual(error.exception.code, 2)
        self.assertNotIn(pins["revision"], stderr.getvalue())

    def test_policy_violation_remains_blocked_even_with_matching_pins(self):
        baseline, receipt, _ = snapshots()
        receipt["status"] = "POLICY_VIOLATION_REVIEW_REQUIRED"
        view = preflight.preview(
            baseline, receipt, pins=expected_pins(baseline, receipt)
        )
        self.assertEqual(view["state"], "POLICY_REVIEW_REQUIRED")
        self.assertFalse(view["pins_match"])


if __name__ == "__main__":
    unittest.main()
