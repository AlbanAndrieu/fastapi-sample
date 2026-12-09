"""Offline correlation contract: no network, DefectDojo access or imports."""

import copy
import runpy
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAST = runpy.run_path(str(ROOT / "nabla/api/sast_evidence.py"))
FIXTURE = runpy.run_path(str(ROOT / "tests/unit/test_sast_evidence.py"))["fixture"]


def snapshots():
    baseline = SAST["project"](FIXTURE(), "2" * 64)
    receipt_data = {
        "model": "nabla-sast-reimport-v1",
        "project": "AlbanAndrieu/fastapi-sample",
        "entityRef": "component:default/fastapi-sample",
        "catalogRevision": "sha256:" + "a" * 64,
        "revision": "e" * 40,
        "report_sha256": "1" * 64,
        "request_key": "b" * 64,
        "test_id": 123,
        "import_id": 456,
        "action_counts": {
            "new": 1,
            "closed": 0,
            "reactivated": 0,
            "untouched": 1,
        },
        "runtime_verified": False,
        "provenance_verified": False,
        "closure_authorized": False,
        "retry_authorized": False,
        "state": "PROCESSED_OBSERVED_UNVERIFIED",
    }
    receipt = SAST["project_reimport"](receipt_data)
    return baseline, receipt, receipt_data


class SastCorrelationTests(unittest.TestCase):
    def test_matching_revision_and_native_report_are_still_unverified(self):
        baseline, receipt, _ = snapshots()
        self.assertEqual(baseline["native_report_sha256"], "1" * 64)
        self.assertEqual(receipt["status"], "PROCESSED_OBSERVED_UNVERIFIED")
        result = SAST["correlate_sast_evidence"](baseline, receipt)
        self.assertEqual(result["status"], "CORRELATED_UNVERIFIED")
        self.assertTrue(result["revision_match"])
        self.assertTrue(result["report_match"])
        for flag in (
            "provenance_verified",
            "runtime_verified",
            "import_authorized",
            "closure_authorized",
        ):
            self.assertFalse(result[flag])
        self.assertNotIn("findings", result)

    def test_rejects_mismatched_sha_and_revision_independently(self):
        baseline, receipt, _ = snapshots()
        cases = (
            ({"revision": "f" * 40}, False, True),
            ({"report_sha256": "f" * 64}, True, False),
            ({"revision": "f" * 40, "report_sha256": "f" * 64}, False, False),
        )
        for changes, expected_revision, expected_report in cases:
            changed = {**receipt, **changes}
            result = SAST["correlate_sast_evidence"](baseline, changed)
            self.assertEqual(result["status"], "MISMATCH")
            self.assertEqual(result["revision_match"], expected_revision)
            self.assertEqual(result["report_match"], expected_report)
            self.assertFalse(result["closure_authorized"])

    def test_missing_stale_and_unverified_evidence_never_match(self):
        baseline, receipt, _ = snapshots()
        states = (
            ("NOT_RUN", "NOT_RUN"),
            ("STALE_OR_MISSING_REPORT", "STALE_OR_MISSING_REPORT"),
            ("UNVERIFIED", "UNVERIFIED"),
        )
        for state, expected in states:
            result = SAST["correlate_sast_evidence"](
                SAST["unavailable"](state), receipt
            )
            self.assertEqual(result["status"], expected)
            result = SAST["correlate_sast_evidence"](
                baseline, SAST["reimport_unavailable"](state)
            )
            self.assertEqual(result["status"], expected)

    def test_pending_and_policy_violation_are_not_success(self):
        baseline, _, original = snapshots()
        pending = SAST["project_reimport"]({
            **original,
            "state": "RECONCILE_REQUIRED",
            "import_id": None,
            "action_counts": None,
        })
        result = SAST["correlate_sast_evidence"](baseline, pending)
        self.assertEqual(result["status"], "RECONCILE_REQUIRED")
        review = SAST["project_reimport"]({
            **original,
            "state": "POLICY_VIOLATION_REVIEW_REQUIRED",
            "action_counts": {**original["action_counts"], "closed": 1},
        })
        self.assertEqual(review["status"], "POLICY_VIOLATION_REVIEW_REQUIRED")
        result = SAST["correlate_sast_evidence"](baseline, review)
        self.assertEqual(result["status"], "POLICY_REVIEW_REQUIRED")
        self.assertFalse(result["closure_authorized"])

    def test_invalid_or_missing_cross_reference_never_correlates(self):
        baseline, receipt, _ = snapshots()
        baseline = copy.deepcopy(baseline)
        baseline["native_report_sha256"] = None
        result = SAST["correlate_sast_evidence"](baseline, receipt)
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertFalse(result["report_match"])


if __name__ == "__main__":
    unittest.main()
