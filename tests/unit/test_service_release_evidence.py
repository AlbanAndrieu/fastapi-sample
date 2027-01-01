"""Network-free REL-01 deterministic version contract."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Load the pure contract without booting FastAPI, Redis, or the ORM.
SPEC = importlib.util.spec_from_file_location(
    "release_evidence_contract",
    Path(__file__).resolve().parents[2] / "nabla/api/service_release_evidence.py",
)
assert SPEC is not None and SPEC.loader is not None
release = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = release
SPEC.loader.exec_module(release)

NOW = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
REV = "sha256:" + "a" * 64


def component(name="web", version="2.1.0", target="2.2.0"):
    evidence = tuple(release.Evidence(axis, name, "component:default/example", "publisher/example", REV, NOW, "fixture", "ok") for axis in release.AGES)
    return release.ComponentRelease(
        "component:default/example",
        name,
        REV,
        "publisher/example",
        version,
        "2.0.0",
        release.VersionPolicy("semver", "maintained_lts", target, "maintained"),
        evidence,
    )


def advisory(row, **changes):
    notice = release.Advisory("CVE-2026-1234", row.product, row.observed_version, "CRITICAL", True, "2.1.1", True, source="fixture")
    return replace(notice, **changes)


class ReleaseContract(unittest.TestCase):
    def assert_state(self, row, expected):
        self.assertEqual(release.evaluate_component(row, now=NOW).state, expected)

    def test_patch_minor_major_and_explicit_no_lts(self):
        row = component()
        self.assert_state(row, "ok")
        self.assert_state(component(target="3.1.0"), "warn")
        self.assert_state(replace(row, policy=replace(row.policy, lifecycle="explicit_no_lts")), "ok")
        self.assert_state(replace(row, policy=replace(row.policy, lifecycle="unknown")), "fail")
        self.assert_state(component(version="3.1.0", target="2.2.0"), "ok")

    def test_eol_or_floating_version_are_not_green(self):
        row = component()
        self.assert_state(replace(row, policy=replace(row.policy, support="eol")), "fail")
        self.assert_state(replace(row, policy=replace(row.policy, support="eol", target="3.0.0")), "warn")
        for value in ("latest", "2", "2.1", "2.1.0-rc.2", "01.2.3"):
            with self.subTest(value=value):
                self.assert_state(replace(row, observed_version=value), "fail")

    def test_critical_patch_and_failure_precedence(self):
        row = component(target="3.0.0")
        urgent = replace(row, advisories=(advisory(row),))
        self.assert_state(urgent, "critical")
        pending = replace(urgent, evidence=tuple(check for check in row.evidence if check.axis != "freshrss"))
        result = release.evaluate_component(pending, now=NOW)
        self.assertEqual(result.state, "fail")
        self.assertIn("freshrss_missing", result.reasons)
        self.assertIn("critical_patch_required", result.reasons)
        self.assertIn("major_upgrade_required", result.reasons)
        self.assertEqual(len(result.critical_advisories), 1)
        self.assert_state(replace(row, advisories=(advisory(row, fix_verified=False),)), "fail")
        self.assert_state(replace(row, advisories=(advisory(row, severity="HIGH", cvss=9.0),)), "critical")

    def test_no_violet_for_other_product_or_fixed_version(self):
        row = component()
        for change in ({"product": "other"}, {"observed_version": "1.0.0"}, {"applicable": False}):
            self.assert_state(replace(row, advisories=(advisory(row, **change),)), "ok")
        self.assert_state(replace(row, advisories=(advisory(row, applicable=None),)), "fail")
        self.assert_state(replace(row, advisories=(advisory(row, fixed_version="latest"),)), "fail")
        self.assert_state(replace(row, advisories=(advisory(row, fixed_version="1.0.0"),)), "fail")
        self.assert_state(replace(row, advisories=(advisory(row, severity="UNKNOWN"),)), "fail")

    def test_freshness_identity_and_bot_scope(self):
        row = component()
        for change in (
            {"observed_at": NOW - timedelta(days=2)},
            {"catalog_revision": "sha256:" + "b" * 64},
            {"status": "error"},
            {"component": "other"},
            {"entity_ref": "component:default/other"},
            {"product": "other"},
            {"observed_at": NOW + timedelta(seconds=1)},
        ):
            self.assert_state(replace(row, evidence=(replace(row.evidence[0], **change), *row.evidence[1:])), "fail")
        self.assert_state(replace(row, expected_bots=("renovate",)), "fail")
        # A complete successful scan without a matching PR remains healthy.
        checks_no_pr = tuple(replace(check, reason="no_matching_pr") if check.axis in release.BOTS else check for check in row.evidence)
        self.assert_state(replace(row, evidence=checks_no_pr), "ok")
        checks = tuple(replace(check, status="not_applicable", reason="manifest explicitly excluded") if check.axis == "dependabot" else check for check in row.evidence)
        self.assert_state(replace(row, evidence=checks, expected_bots=("renovate",)), "ok")
        self.assert_state(replace(row, evidence=(*row.evidence, row.evidence[0])), "fail")

    def test_calver_and_vendor_never_infer_breaking_changes(self):
        row = component(version="2026.12.1", target="2027.1.0")
        row = replace(row, policy=replace(row.policy, strategy="calver"))
        self.assert_state(row, "fail")
        self.assert_state(replace(row, policy=replace(row.policy, major_required=False)), "ok")
        self.assert_state(replace(row, policy=replace(row.policy, major_required=True)), "warn")
        vendor = replace(row, observed_version="R7", policy=release.VersionPolicy("vendor", "explicit_no_lts", "R8", "maintained", True, "newer"))
        self.assert_state(vendor, "warn")
        self.assert_state(replace(vendor, policy=replace(vendor.policy, target_relation=None)), "fail")

    def test_multi_image_partial_and_exclusions(self):
        first, second = component(), component("worker", target="3.0.0")
        self.assertEqual(release.evaluate_service((first, second), now=NOW).state, "warn")
        urgent = replace(first, advisories=(advisory(first),))
        self.assertEqual(release.evaluate_service((urgent, second), now=NOW).state, "critical")
        failed = replace(second, evidence=())
        self.assertEqual(release.evaluate_service((urgent, failed), now=NOW).state, "fail")
        self.assertEqual(release.evaluate_service((first, first), now=NOW).state, "fail")
        self.assertEqual(release.evaluate_service((first, replace(second, catalog_revision="sha256:" + "b" * 64)), now=NOW).state, "fail")
        self.assertEqual(release.evaluate_service((), now=NOW).state, "fail")
        self.assert_state(replace(first, exclusion_reason="non-versioned logical service"), "fail")
        self.assert_state(replace(first, exclusion_reason="non-versioned logical service", exclusion_verified=True), "not_applicable")
        self.assertEqual(len(release.evaluate_service((first, second), now=NOW).components), 2)


if __name__ == "__main__":
    unittest.main()
