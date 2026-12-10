"""Preflight is a private offline structure check, never deployment authorization."""

import contextlib
import io
import json
import sys
import unittest
from unittest.mock import patch

from scripts.security import sast_evidence_preflight as preflight
from tests.unit.test_sast_correlation import snapshots


class SastEvidencePreflightTests(unittest.TestCase):
    def test_preview_emits_status_only_without_private_report_metadata(self):
        baseline, receipt, _ = snapshots()
        view = preflight.preview(baseline, receipt)
        self.assertEqual(view["state"], "CORRELATED_UNVERIFIED")
        self.assertTrue(view["structural_correlation_only"])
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
        with (
            patch.object(preflight, "read_sast_evidence", return_value=baseline),
            patch.object(
                preflight,
                "read_sast_reimport_evidence",
                return_value={"status": "NOT_RUN"},
            ),
            patch.object(sys, "argv", ["preflight", "--check"]),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(preflight.main(), 2)
        response = json.loads(output.getvalue())
        self.assertEqual(response["state"], "NOT_RUN")
        self.assertFalse(response["deployment_authorized"])

    def test_main_returns_reviewable_only_for_matching_evidence(self):
        baseline, receipt, _ = snapshots()
        with (
            patch.object(preflight, "read_sast_evidence", return_value=baseline),
            patch.object(
                preflight, "read_sast_reimport_evidence", return_value=receipt
            ),
            patch.object(sys, "argv", ["preflight", "--check"]),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(preflight.main(), 0)
        response = json.loads(output.getvalue())
        self.assertEqual(response["state"], "CORRELATED_UNVERIFIED")
        self.assertFalse(response["deployment_authorized"])


if __name__ == "__main__":
    unittest.main()
