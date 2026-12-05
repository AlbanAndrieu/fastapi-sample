"""Private Compose-to-FastAPI v1 DTO tests; no API, network or collector."""

from __future__ import annotations

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import unittest

# Load the pure contract without starting the app or importing provider clients.
SOURCE = Path(__file__).resolve().parents[2] / "nabla/api/homelab_profile_preview.py"
SPEC = importlib.util.spec_from_file_location("profile_preview_contract", SOURCE)
assert SPEC and SPEC.loader
contract = importlib.util.module_from_spec(SPEC)
# Pydantic's forward-reference resolver needs the module in sys.modules.
import sys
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
        for key, value in (("securityAccepted", True), ("resourceBudgetAccepted", True),
                           ("applySupported", 0), ("schemaVersion", True), ("schemaVersion", 2),
                           ("profiles", ["deception"]), ("profiles", ["core", "core"])):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                payload = fixture()
                payload["profile_preview"][key] = value
                self.project(payload)
        for key, value in (("currentProfileVerified", True), ("snapshotState", "VERIFIED"),
                           ("applySupported", True), ("schemaVersion", 2)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                payload = fixture()
                payload["profile_preview"]["delta"][key] = value
                self.project(payload)

    def test_incomplete_overlapping_and_forged_waves_refused(self):
        for start, stop in (([["db"], ["sample"]], [["sample"], ["db"]]),
                            ([["db", "db"], ["sample"]], [["sample"], ["db", "db"]]),
                            ([["db", "redis"], ["sample"]], [["db", "redis"], ["sample"]]),
                            ([["db", "redis"], ["secret"]], [["secret"], ["redis", "db"]])):
            with self.subTest(start=start, stop=stop), self.assertRaises(ValueError):
                self.project(fixture() | {"start_waves": start, "stop_waves": stop})
        for field, values in (("stoppedTargetReview", ["db"]), ("outsideStopped", ["sample"]),
                              ("nonActiveCatalogRunning", ["unknown"]), ("unmappedObservedApps", ["sample"])):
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


if __name__ == "__main__":
    unittest.main()
