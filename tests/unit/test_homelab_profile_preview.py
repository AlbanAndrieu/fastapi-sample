"""Private Compose-to-FastAPI v1 DTO tests; no API, network or collector."""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
import importlib.util
import json
from pathlib import Path
import sys
import unittest

# Load the pure contract without starting the app or importing provider clients.
SOURCE = Path(__file__).resolve().parents[2] / "nabla/api/homelab_profile_preview.py"
SPEC = importlib.util.spec_from_file_location("profile_preview_contract", SOURCE)
assert SPEC and SPEC.loader
contract = importlib.util.module_from_spec(SPEC)
# Pydantic's forward-reference resolver needs the module in sys.modules.

sys.modules[SPEC.name] = contract
SPEC.loader.exec_module(contract)

REVISIONS = {
    "expected_catalog_revision": "sha256:" + "a" * 64,
    "expected_operator_revision": "sha256:" + "b" * 64,
    "expected_profile_revision": "sha256:" + "c" * 64,
}


def fixture():
    return {
        "profile_preview": {
            "schemaVersion": 1,
            "mode": "read-only-preview",
            "profile": "core",
            "profiles": ["core"],
            "catalogRevision": REVISIONS["expected_catalog_revision"],
            "operatorRevision": REVISIONS["expected_operator_revision"],
            "profileRevision": REVISIONS["expected_profile_revision"],
            "rootEntityRefs": ["component:default/sample"],
            "rootApps": ["sample"],
            "dependencyApps": ["db", "redis"],
            "externalDependenciesNotVerified": ["workstation-ollama"],
            "observedOutsideProfile": ["sentry", "legacy"],
            "securityAccepted": False,
            "resourceBudgetAccepted": False,
            "applySupported": False,
            "delta": {
                "schemaVersion": 1,
                "mode": "REVIEW_ONLY",
                "snapshotRevision": "sha256:" + "d" * 64,
                "snapshotState": "UNVERIFIED",
                "currentProfileVerified": False,
                "keptRunning": ["db"],
                "stoppedTargetReview": ["sample"],
                "targetStateReview": ["redis"],
                "runningOutsideTargetReview": ["sentry", "legacy"],
                "outsideStateReview": ["unknown"],
                "outsideStopped": ["retired"],
                "unmappedObservedApps": ["unknown"],
                "nonActiveCatalogRunning": ["legacy"],
                "applySupported": False,
            },
        },
        "start_waves": [["db", "redis"], ["sample"]],
        "stop_waves": [["sample"], ["redis", "db"]],
        "irrelevant_raw_metadata": "SYNTHETIC_SECRET",
    }


class OperationalProfilePreviewTests(unittest.TestCase):
    def project(self, payload, **overrides):
        return contract.project_operational_profile_review(payload, **(REVISIONS | overrides)).model_dump()

    def test_preview_remains_unverified_and_does_not_export_raw_data(self):
        result = self.project(fixture())
        self.assertEqual(result["schemaVersion"], 1)
        self.assertEqual(result["observation"], "UNVERIFIED_OFFLINE_SNAPSHOT")
        self.assertIsNone(result["currentProfile"])
        self.assertIsNone(result["observedAt"])
        self.assertIs(result["applySupported"], False)
        self.assertIs(result["resourceBudgetAccepted"], False)
        self.assertEqual(result["preview"]["delta"]["stoppedTargetReview"], ["sample"])
        self.assertEqual(result["preview"]["delta"]["runningOutsideTargetReview"], ["sentry", "legacy"])
        self.assertEqual(result["startWaves"], [["db", "redis"], ["sample"]])
        self.assertNotIn("SYNTHETIC_SECRET", json.dumps(result))

    def test_revisions_are_checked_independently(self):
        for field in REVISIONS:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "revision mismatch"):
                self.project(fixture(), **{field: "sha256:" + "f" * 64})

    def test_forged_security_and_schema_flags_refused(self):
        for key, value in (
            ("securityAccepted", True),
            ("resourceBudgetAccepted", True),
            ("applySupported", 0),
            ("schemaVersion", True),
            ("schemaVersion", 2),
            ("profiles", ["deception"]),
            ("profiles", ["core", "core"]),
        ):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                payload = fixture()
                payload["profile_preview"][key] = value
                self.project(payload)
        for key, value in (
            ("currentProfileVerified", True),
            ("snapshotState", "VERIFIED"),
            ("applySupported", True),
            ("schemaVersion", 2),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                payload = fixture()
                payload["profile_preview"]["delta"][key] = value
                self.project(payload)

    def test_incomplete_overlapping_and_forged_waves_refused(self):
        for start, stop in (
            ([["db"], ["sample"]], [["sample"], ["db"]]),
            ([["db", "db"], ["sample"]], [["sample"], ["db", "db"]]),
            ([["db", "redis"], ["sample"]], [["db", "redis"], ["sample"]]),
            ([["db", "redis"], ["secret"]], [["secret"], ["redis", "db"]]),
        ):
            with self.subTest(start=start, stop=stop), self.assertRaises(ValueError):
                self.project(fixture() | {"start_waves": start, "stop_waves": stop})
        for field, values in (
            ("stoppedTargetReview", ["db"]),
            ("outsideStopped", ["sample"]),
            ("nonActiveCatalogRunning", ["unknown"]),
            ("unmappedObservedApps", ["sample"]),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                payload = fixture()
                payload["profile_preview"]["delta"][field] = values
                self.project(payload)

    def test_unknown_fields_and_bad_ids_are_not_exposed_in_errors(self):
        initial = fixture()
        for field, value in (("secret", "SYNTHETIC_SECRET"), ("rootApps", ["/SYNTHETIC_SECRET"])):
            payload = deepcopy(initial)
            payload["profile_preview"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError) as raised:
                self.project(payload)
            self.assertNotIn("SYNTHETIC_SECRET", str(raised.exception))


NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def receipt(kind, **overrides):
    value = {
        "schemaVersion": 1,
        "kind": kind,
        "profileRevision": REVISIONS["expected_profile_revision"],
        "sourceSha": "e" * 40,
        "checkedAt": "2026-12-23T10:00:00Z",
        "result": "PASS",
    }
    return value | overrides


class ProfileReceiptTests(unittest.TestCase):
    """TP-08 : reçus Compose isolation/ressource/rollback, jamais acceptés par défaut."""

    def states(self, receipts):
        payload = fixture() | {"receipts": receipts}
        result = contract.project_operational_profile_review(payload, now=NOW, **REVISIONS).model_dump()
        return {item["kind"]: item["state"] for item in result["receipts"]}

    def test_absent_receipts_stay_not_run(self):
        for receipts in (None, [], "not-a-list", {"kind": "isolation"}):
            with self.subTest(receipts=receipts):
                self.assertEqual(set(self.states(receipts).values()), {"NOT_RUN"})

    def test_fresh_matching_receipts_are_received_not_accepted(self):
        result = self.states([receipt("isolation"), receipt("resource"), receipt("rollback")])
        self.assertEqual(result, {"isolation": "RECEIVED", "resource": "RECEIVED", "rollback": "RECEIVED"})

    def test_other_revision_invalid_or_duplicate_receipts_are_refused(self):
        for bad in (
            receipt("isolation", profileRevision="sha256:" + "f" * 64),
            receipt("isolation", schemaVersion=2),
            receipt("isolation", result="ACCEPTED"),
            receipt("isolation", checkedAt="2026-13-40T99:00:00Z"),
            receipt("isolation", sourceSha="SYNTHETIC_SECRET"),
            receipt("isolation", unexpected="SYNTHETIC_SECRET"),
        ):
            with self.subTest(bad=bad):
                self.assertEqual(self.states([bad])["isolation"], "REFUSED")
        self.assertEqual(self.states([receipt("rollback"), receipt("rollback")])["rollback"], "REFUSED")

    def test_stale_future_failed_and_not_run_results_are_distinct(self):
        cases = (
            (receipt("resource", checkedAt="2026-12-21T12:00:00Z"), "STALE"),
            (receipt("resource", checkedAt="2026-12-23T13:00:00Z"), "STALE"),
            (receipt("resource", result="FAIL"), "FAILED"),
            (receipt("resource", result="NOT_RUN"), "NOT_RUN"),
        )
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(self.states([value])["resource"], expected)

    def test_receipt_errors_never_leak_raw_values(self):
        payload = fixture() | {"receipts": [receipt("isolation", unexpected="SYNTHETIC_SECRET")]}
        result = contract.project_operational_profile_review(payload, now=NOW, **REVISIONS)
        self.assertNotIn("SYNTHETIC_SECRET", result.model_dump_json())


if __name__ == "__main__":
    unittest.main()
