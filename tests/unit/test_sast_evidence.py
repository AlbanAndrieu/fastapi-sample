"""Offline SARIF derived baseline projection tests (no scanner or network)."""

import copy
import hashlib
import json
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SAST = runpy.run_path(str(ROOT / "nabla/api/sast_evidence.py"))


def fixture() -> dict:
    return {
        "$schema": SAST["SCHEMA_URI"],
        "version": "2.1.0",
        "runs": [
            {
                "tool": {"driver": {"name": "Nabla SARIF baseline", "version": "1"}},
                "results": [
                    {
                        "ruleId": "test.rule",
                        "fingerprints": {"matchBasedId/v1": "a" * 128 + "_0"},
                        "message": {"text": SAST["GENERIC_MESSAGE"]},
                        "level": "warning",
                        "baselineState": "new",
                    },
                    {
                        "ruleId": "test.rule",
                        "fingerprints": {"matchBasedId/v1": "b" * 128 + "_1"},
                        "message": {"text": SAST["GENERIC_MESSAGE"]},
                        "level": "error",
                        "baselineState": "absent",
                    },
                ],
                "properties": {
                    "nabla": {
                        "profile": "opengrep-full-checkout-v1",
                        "scanner": "Opengrep",
                        "scannerVersion": "1.12.0",
                        "repository": "AlbanAndrieu/fastapi-sample",
                        "rulesSha256": "c" * 64,
                        "beforeRevision": "d" * 40,
                        "afterRevision": "e" * 40,
                        "beforeReportSha256": "f" * 64,
                        "afterReportSha256": "1" * 64,
                        "closureAuthorized": False,
                        "derivedOnly": True,
                    },
                },
            },
        ],
    }


class SastEvidenceTests(unittest.TestCase):
    def test_sanitized_aggregate_never_reports_closure(self):
        document = fixture()
        document["runs"][0]["results"][0]["ruleId"] = "DO_NOT_COPY_PRIVATE_RULE"
        projection = SAST["project"](document, "2" * 64)
        self.assertEqual(projection["status"], "OBSERVATION_ONLY")
        self.assertEqual(projection["counts"], {"new": 1, "unchanged": 0, "updated": 0, "absent": 1})
        self.assertEqual(projection["observed_current"], 1)
        self.assertEqual(projection["not_observed"], 1)
        self.assertEqual(projection["before_revision"], "d" * 40)
        self.assertEqual(projection["counts_by_level"]["warning"]["new"], 1)
        self.assertEqual(projection["counts_by_level"]["error"]["absent"], 1)
        self.assertEqual(projection["counts_by_level"]["error"]["new"], 0)
        self.assertEqual(projection["after_revision"], "e" * 40)
        self.assertNotIn("DO_NOT_COPY_PRIVATE_RULE", json.dumps(projection))
        self.assertFalse(projection["closure_authorized"])
        self.assertFalse(projection["import_authorized"])
        self.assertFalse(projection["coverage_verified"])
        self.assertEqual(projection["freshness"], "UNVERIFIED")

    def test_four_oasis_states_without_resolved(self):
        document = fixture()
        first = document["runs"][0]["results"][0]
        second = document["runs"][0]["results"][1]
        first["baselineState"] = "unchanged"
        second["baselineState"] = "updated"
        projection = SAST["project"](document, "3" * 64)
        self.assertEqual(projection["counts"]["unchanged"], 1)
        self.assertEqual(projection["counts"]["updated"], 1)
        self.assertNotIn("resolved", projection)
        first["baselineState"] = "resolved"
        self.assertEqual(SAST["project"](document, "3" * 64)["status"], "UNVERIFIED")

    def test_derived_only_and_provenance_fail_closed(self):
        baseline = fixture()
        for field, invalid in (
            ("derivedOnly", False),
            ("closureAuthorized", True),
            ("repository", "other/repo"),
            ("rulesSha256", "not-a-sha"),
            ("afterRevision", "not-a-commit"),
        ):
            document = copy.deepcopy(baseline)
            document["runs"][0]["properties"]["nabla"][field] = invalid
            self.assertEqual(SAST["project"](document, "4" * 64)["status"], "UNVERIFIED", field)

    def test_duplicates_partial_and_raw_evidence_rejected(self):
        baseline = fixture()
        document = copy.deepcopy(baseline)
        document["runs"][0]["results"].append(copy.deepcopy(document["runs"][0]["results"][0]))
        self.assertEqual(SAST["project"](document, "5" * 64)["status"], "UNVERIFIED")
        for field, value in (("locations", []), ("fixes", []), ("suppressions", [])):
            document = copy.deepcopy(baseline)
            document["runs"][0]["results"][0][field] = value
            self.assertEqual(SAST["project"](document, "5" * 64)["status"], "UNVERIFIED")
        document = copy.deepcopy(baseline)
        document["runs"][0]["results"] = [document["runs"][0]["results"][0]] * (SAST["MAX_RESULTS"] + 1)
        self.assertEqual(SAST["project"](document, "5" * 64)["status"], "UNVERIFIED")

    def test_private_mount_and_file_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "baseline.sarif"
            reader = SAST["read_sast_evidence"]
            self.assertEqual(reader(path, enabled=True)["status"], "NOT_RUN")
            raw = json.dumps(fixture()).encode("utf-8")
            path.write_bytes(raw)
            path.chmod(0o644)
            self.assertEqual(reader(path, enabled=True)["status"], "UNVERIFIED")  # 0644
            path.chmod(0o600)
            self.assertEqual(reader(path, enabled=True)["status"], "OBSERVATION_ONLY")
            self.assertEqual(reader(path, enabled=True)["baseline_sha256"], hashlib.sha256(raw).hexdigest())
            link = path.with_name("symlink.sarif")
            link.symlink_to(path)
            self.assertEqual(reader(link, enabled=True)["status"], "UNVERIFIED")
            path.write_bytes(b"not a sarif document")
            self.assertEqual(reader(path, enabled=True)["status"], "UNVERIFIED")

    def test_duplicate_keys_unexpected_properties_and_unavailable_counts(self):
        document = fixture()
        document["runs"][0]["properties"]["untrusted"] = {"private": "do not leak"}
        self.assertEqual(SAST["project"](document, "4" * 64)["status"], "UNVERIFIED")
        self.assertIsNone(SAST["project"](fixture(), "bad-digest")["counts_by_level"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "baseline.sarif"
            path.write_text(
                json.dumps(fixture()).replace(
                    '"version": "2.1.0"',
                    '"version": "2.0", "version": "2.1.0"',
                ),
            )
            path.chmod(0o600)
            result = SAST["read_sast_evidence"](path, enabled=True)
            self.assertEqual(result["status"], "UNVERIFIED")
            self.assertIsNone(result["counts_by_level"])

    def test_opt_in_gate_defaults_to_not_run(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "baseline.sarif"
            path.write_text(json.dumps(fixture()), encoding="utf-8")
            path.chmod(0o600)
            reader = SAST["read_sast_evidence"]
            with patch.dict(os.environ, {"HOMELAB_SAST_EVIDENCE_ENABLED": "false"}):
                result = reader(path)
                self.assertEqual(result["status"], "NOT_RUN")
                self.assertIsNone(result["counts"])
            with patch.dict(os.environ, {"HOMELAB_SAST_EVIDENCE_ENABLED": "TRUE"}):
                self.assertEqual(reader(path)["status"], "NOT_RUN")
            with patch.dict(os.environ, {"HOMELAB_SAST_EVIDENCE_ENABLED": "true"}):
                self.assertEqual(reader(path)["status"], "OBSERVATION_ONLY")
            self.assertEqual(reader(path, enabled=False)["status"], "NOT_RUN")

    def test_same_size_evidence_rewrite_during_read_is_unverified(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "baseline.sarif"
            path.write_text(json.dumps(fixture()), encoding="utf-8")
            path.chmod(0o600)
            original_fstat = os.fstat
            calls = 0

            def concurrent_touch(fd):
                nonlocal calls
                calls += 1
                if calls == 2:
                    info = path.stat()
                    os.utime(
                        path,
                        ns=(info.st_atime_ns, info.st_mtime_ns + 1000),
                    )
                return original_fstat(fd)

            with patch.object(os, "fstat", side_effect=concurrent_touch):
                result = SAST["read_sast_evidence"](path, enabled=True)
            self.assertEqual(result["status"], "UNVERIFIED")
            self.assertIsNone(result["counts"])
            self.assertGreaterEqual(calls, 2)

    def test_replaced_evidence_inode_during_read_is_unverified(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "baseline.sarif"
            raw = json.dumps(fixture()).encode("utf-8")
            path.write_bytes(raw)
            path.chmod(0o600)
            original_fstat = os.fstat
            calls = 0

            def concurrent_replacement(fd):
                nonlocal calls
                calls += 1
                stat_before = original_fstat(fd)
                if calls == 2:
                    path.unlink()
                    path.write_bytes(raw)
                    path.chmod(0o600)
                return stat_before

            with patch.object(os, "fstat", side_effect=concurrent_replacement):
                result = SAST["read_sast_evidence"](path, enabled=True)
            self.assertEqual(result["status"], "UNVERIFIED")
            self.assertIsNone(result["counts"])
            self.assertGreaterEqual(calls, 2)

    def test_expired_evidence_is_not_current(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "baseline.sarif"
            path.write_text(json.dumps(fixture()), encoding="utf-8")
            path.chmod(0o600)
            os.utime(path, (1, 1))
            result = SAST["read_sast_evidence"](path, enabled=True)
            self.assertEqual(result["status"], "STALE_OR_MISSING_REPORT")
            self.assertIsNone(result["counts"])
            self.assertEqual(result["freshness"], "UNVERIFIED")
            self.assertFalse(result["closure_authorized"])

    def test_reimport_projection_and_policy_violation(self):
        fixture = {
            "model": "nabla-sast-reimport-v1",
            "project": SAST["PROJECT"],
            "entityRef": "component:default/fastapi-sample",
            "catalogRevision": "sha256:" + "a" * 64,
            "revision": "b" * 40,
            "report_sha256": "c" * 64,
            "request_key": "d" * 64,
            "test_id": 1,
            "import_id": 2,
            "action_counts": {"new": 1, "closed": 0, "reactivated": 1, "untouched": 2},
            "runtime_verified": False,
            "provenance_verified": False,
            "closure_authorized": False,
            "retry_authorized": False,
            "state": "PROCESSED_OBSERVED_UNVERIFIED",
        }
        project = SAST["project_reimport"]
        result = project(fixture)
        self.assertEqual(result["status"], fixture["state"])
        self.assertEqual(result["action_counts"], fixture["action_counts"])
        self.assertNotIn("request_key", result)
        self.assertNotIn("resolved", result)
        self.assertEqual(result["freshness"], "UNVERIFIED")
        for field, invalid in (
            ("test_id", True),
            ("import_id", None),
            ("revision", "bad"),
            ("project", "another/repo"),
            ("closure_authorized", True),
            ("provenance_verified", True),
            ("retry_authorized", True),
            ("action_counts", {"new": 0, "closed": 1, "reactivated": 0, "untouched": 0}),
            ("action_counts", {"new": True, "closed": 0, "reactivated": 0, "untouched": 0}),
            ("action_counts", {"new": 10000, "closed": 0, "reactivated": 1, "untouched": 0}),
        ):
            self.assertEqual(project({**fixture, field: invalid})["status"], "UNVERIFIED", field)
        self.assertEqual(project({**fixture, "raw_response": "private"})["status"], "UNVERIFIED")
        pending = {**fixture, "state": "RECONCILE_REQUIRED", "import_id": None, "action_counts": None}
        self.assertEqual(project(pending)["status"], "RECONCILE_REQUIRED")
        self.assertIsNone(project(pending)["action_counts"])
        violation = {
            **fixture,
            "state": "POLICY_VIOLATION_REVIEW_REQUIRED",
            "action_counts": {**fixture["action_counts"], "closed": 1},
        }
        self.assertEqual(project(violation)["status"], violation["state"])
        self.assertFalse(project(violation)["closure_authorized"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sast-reimport.json"
            reader = SAST["read_sast_reimport_evidence"]
            self.assertEqual(reader(path, enabled=True)["status"], "NOT_RUN")
            path.write_text(json.dumps(fixture))
            path.chmod(0o600)
            self.assertEqual(reader(path, enabled=True)["status"], fixture["state"])
            link = path.with_name("hardlink.json")
            link.hardlink_to(path)
            self.assertEqual(reader(path, enabled=True)["status"], "UNVERIFIED")
            link.unlink()
            path.write_text(json.dumps(fixture).replace('"test_id": 1', '"test_id": 2, "test_id": 1'))
            self.assertEqual(reader(path, enabled=True)["status"], "UNVERIFIED")
            path.write_text(json.dumps(fixture))
            with patch.dict(os.environ, {"HOMELAB_SAST_EVIDENCE_ENABLED": "false"}):
                self.assertEqual(reader(path)["status"], "NOT_RUN")
            with patch.dict(os.environ, {"HOMELAB_SAST_EVIDENCE_ENABLED": "true"}):
                self.assertEqual(reader(path)["status"], fixture["state"])
            os.utime(path, (1, 1))
            self.assertEqual(reader(path, enabled=True)["status"], "STALE_OR_MISSING_REPORT")
            self.assertIsNone(reader(path, enabled=True)["action_counts"])
            path.write_text("x" * 8193)
            self.assertIsNone(reader(path, enabled=True)["action_counts"])

    def test_route_is_owner_only(self):
        policy = runpy.run_path(str(ROOT / "nabla/route_policy.py"))
        self.assertEqual(policy["route_policy_for"]("/api/homelab/sast-evidence").visibility.value, "OWNER")
        routes = (ROOT / "nabla/api/health_routes.py").read_text(encoding="utf-8")
        block = routes.split('"/api/homelab/sast-evidence"', 1)[1].split("@app.get", 1)[0]
        self.assertIn("owner_ui_authenticated(request, get_settings())", block)
        self.assertIn("status_code=403", block)
        self.assertIn("_PRIVATE_NO_STORE_HEADERS", block)
        self.assertEqual(
            policy["route_policy_for"]("/api/homelab/ctem-evidence").visibility.value,
            "OWNER",
        )
        ctem = routes.split('"/api/homelab/ctem-evidence"', 1)[1].split("@app.get", 1)[0]
        self.assertIn("owner_ui_authenticated(request, get_settings())", ctem)
        self.assertIn("status_code=403", ctem)
        self.assertIn("_PRIVATE_NO_STORE_HEADERS", ctem)
        self.assertIn("sast = read_sast_evidence()", ctem)
        self.assertIn('"sast": sast,', ctem)
        self.assertIn("reimport = read_sast_reimport_evidence()", ctem)
        self.assertIn('"sast_reimport": reimport,', ctem)
        self.assertIn('"crypto": read_crypto_evidence()', ctem)
        self.assertIn('"closure_authorized": False', ctem)


if __name__ == "__main__":
    unittest.main()
