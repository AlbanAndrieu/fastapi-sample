"""Offline profile and isolated ZAP contracts. No Docker or network required."""

from __future__ import annotations

import argparse
import copy
import importlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from scripts.security import dast_internal as guard
from scripts.security import dast_profiles as profiles

ZAP = importlib.import_module("scripts.security.zap_access_scan")
NETWORK = "a" * 64
CONTAINER = "b" * 64
ENV = {"AGENT_EXECUTION_MODE": "workstation", "NABLA_SCAN_RUN_ID": "manual-fixture"}
ROOT = Path(__file__).resolve().parents[2]


def network_fixture():
    return {
        "Id": NETWORK,
        "Name": profiles.INTERNAL_NETWORK,
        "Driver": "bridge",
        "Internal": True,
        "Labels": {profiles.FIXTURE_LABEL: profiles.FIXTURE_VALUE},
        "Containers": {CONTAINER: {"Name": "dast-target"}},
    }


def container_fixture():
    return {
        "networks": {profiles.INTERNAL_NETWORK: {"NetworkID": NETWORK}},
        "labels": {profiles.FIXTURE_LABEL: profiles.FIXTURE_VALUE},
        "privileged": False,
        "ports": {},
        "mounts": [],
        "running": True,
    }


class DastProfilesContract(unittest.TestCase):
    def test_plans_never_claim_execution(self):
        for tool, profile, target in profiles.ADAPTERS:
            result = profiles.plan(tool, profile, target)
            self.assertEqual(result["state"], "NOT_RUN")
            self.assertEqual(result["edgeExpected"], profile == "external")
            self.assertNotIn("origin", result)
        self.assertEqual(profiles.plan("strix", "internal", "fixture")["adapter"], "worker-required")

    def test_foreign_mixed_and_agentic_external_scope_rejected(self):
        for tool, profile, target in (
            ("zap", "internal", "truenas"),
            ("zap", "external", "fixture"),
            ("nuclei", "external", "https://foreign.test/"),
            ("strix", "external", "cloud"),
            ("unknown", "internal", "fixture"),
        ):
            with self.subTest(tool=tool, profile=profile, target=target), self.assertRaises(ValueError):
                profiles.select_scope(tool, profile, target)

    def test_internal_manual_opt_in_required(self):
        guard.require_manual(ENV, True)
        for env, confirmed in (
            (ENV, False),
            ({}, True),
            (ENV | {"CI": "true"}, True),
            (ENV | {"GITHUB_ACTIONS": "true"}, True),
            (ENV | {"GITHUB_RUN_ID": "42"}, True),
        ):
            with self.subTest(env=env, confirmed=confirmed), self.assertRaises(ValueError):
                guard.require_manual(env, confirmed)

    def test_isolated_network_and_single_fixture(self):
        self.assertEqual(guard._require_fixture_network(network_fixture()), (NETWORK, {"dast-target": CONTAINER}))
        for changes in (
            {"Internal": False},
            {"Driver": "overlay"},
            {"Labels": {}},
            {"Containers": {}},
            {"Containers": {CONTAINER: {"Name": "real-production"}}},
            {"Containers": {CONTAINER: {"Name": "dast-target"}, "c" * 64: {"Name": "other"}}},
            {"Id": "bridge"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                guard._require_fixture_network(network_fixture() | changes)

    def test_target_cannot_publish_ports_mount_data_or_join_another_network(self):
        guard._require_fixture_container(container_fixture(), NETWORK)
        for changes in (
            {"networks": {"bridge": {"NetworkID": NETWORK}}},
            {"networks": container_fixture()["networks"] | {"bridge": {}}},
            {"ports": {"8091/tcp": [{"HostPort": "8091"}]}},
            {"mounts": [{"Source": "private-data"}]},
            {"privileged": True},
            {"running": False},
            {"capAdd": ["SYS_ADMIN"]},
            {"devices": [{"PathOnHost": "/dev/sda"}]},
            {"labels": {}},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                guard._require_fixture_container(container_fixture() | changes, NETWORK)

    def test_only_named_synthetic_dependencies_and_tmpfs_are_allowed(self):
        members = network_fixture()["Containers"] | {"c" * 64: {"Name": "dast-db"}, "d" * 64: {"Name": "dast-redis"}}
        self.assertEqual(len(guard._require_fixture_network(network_fixture() | {"Containers": members})[1]), 3)
        database = container_fixture() | {"mounts": [{"Type": "tmpfs", "Destination": "/var/lib/postgresql/data"}]}
        guard._require_fixture_container(database, NETWORK, "dast-db")
        with self.assertRaises(ValueError):
            guard._require_fixture_container(database, NETWORK, "dast-target")
        with self.assertRaises(ValueError):
            guard._require_fixture_container(container_fixture() | {"mounts": [{"Type": "volume", "Destination": "/var/lib/postgresql/data"}]}, NETWORK, "dast-db")

    def test_compose_fixture_never_exposes_ports_or_mounts_private_data(self):
        fixture = yaml.safe_load((ROOT / "compose.dast.yaml").read_text())
        network = fixture["networks"]["fixture"]
        self.assertIs(network["internal"], True)
        self.assertEqual(network["name"], profiles.INTERNAL_NETWORK)
        self.assertEqual(set(fixture["services"]), set(guard.FIXTURE_MEMBERS))
        for name, service in fixture["services"].items():
            self.assertEqual(service["networks"], ["fixture"])
            self.assertEqual(service["profiles"], ["dast-internal"])
            self.assertEqual(service["pull_policy"], "never")
            self.assertEqual(service["labels"][profiles.FIXTURE_LABEL], profiles.FIXTURE_VALUE)
            for forbidden in ("volumes", "ports", "env_file", "privileged", "network_mode", "devices"):
                self.assertNotIn(forbidden, service)
            self.assertEqual(set(service.get("tmpfs", [])), guard.FIXTURE_MEMBERS[name])

    def test_network_verification_uses_inspected_ids(self):
        with patch.object(guard, "_inspect", side_effect=[[network_fixture()], container_fixture()]) as inspect:
            self.assertEqual(guard.verify_network(), (NETWORK, (("dast-target", CONTAINER),)))
        self.assertEqual(inspect.call_args_list[1].args[0][-1], CONTAINER)

    def test_network_failure_does_not_log_docker_details(self):
        with (
            patch.object(guard, "_inspect", side_effect=subprocess.CalledProcessError(1, ["docker"], stderr="private")),
            self.assertRaisesRegex(ValueError, "ISOLATION_NOT_VERIFIED"),
        ):
            guard.verify_network()

    def test_internal_preflight_is_in_same_network_and_does_not_pull(self):
        with patch.object(guard.subprocess, "run") as run:
            guard.preflight_internal(ZAP.IMAGE, NETWORK, [("/openapi.json", None)], {"User-Agent": "scan"})
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("--network") + 1], NETWORK)
        self.assertIn("--pull=never", command)
        self.assertIn(profiles.INTERNAL_ORIGIN, command)
        self.assertNotIn("--privileged", command)

    def test_internal_reports_cannot_reuse_external_or_stale_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "new"
            with self.assertRaises(ValueError):
                guard.new_report_dir(ROOT / "reports" / "dast", ROOT)
            self.assertEqual(guard.new_report_dir(path, ROOT).stat().st_mode & 0o777, 0o700)
            with self.assertRaises(FileExistsError):
                guard.new_report_dir(path, ROOT)

    def test_internal_config_never_forwards_access_token(self):
        with patch.dict(os.environ, ENV | {"CF_ACCESS_CLIENT_SECRET": "fake-secret"}, clear=True):
            origin, _, props = ZAP._scan_context(None, NETWORK, ROOT / "private-fixture")
            self.assertEqual(origin, profiles.INTERNAL_ORIGIN)
            self.assertNotIn("CF-Access", props)
            self.assertNotIn("fake-secret", props)
            self.assertIn(r"^http://dast-target:8080/.*$", props)
            with self.assertRaises(ValueError):
                ZAP._scan_context(("fake-id", "fake-secret"), NETWORK, ROOT / "private-fixture")

    def test_external_configuration_is_unchanged(self):
        with patch.dict(os.environ, {"GITHUB_RUN_ID": "123"}, clear=True):
            origin, _, props = ZAP._scan_context(("fake-id", "fake-secret"), None, None)
        self.assertEqual(origin, profiles.TRUENAS_ORIGIN)
        self.assertIn("CF-Access-Client-Secret", props)
        self.assertNotIn("dast-target", props)

    def test_no_docker_if_ci_attempts_internal_profile(self):
        args = argparse.Namespace(target="root", output_dir=None, confirm_isolated_fixture=True)
        with patch.dict(os.environ, ENV | {"CI": "true"}, clear=True), patch.object(ZAP, "verify_network") as verify:
            self.assertEqual(ZAP.run_internal(args), 2)
        verify.assert_not_called()

    def test_network_drift_stops_before_scan(self):
        with tempfile.TemporaryDirectory() as temp:
            args = argparse.Namespace(target="root", output_dir=Path(temp).resolve() / "new", confirm_isolated_fixture=True)
            with (
                patch.dict(os.environ, ENV, clear=True),
                patch.object(ZAP, "verify_network", side_effect=[(NETWORK, (("dast-target", CONTAINER),)), (NETWORK, (("dast-target", "c" * 64),))]),
                patch.object(ZAP, "preflight_internal"),
                patch.object(ZAP, "scan") as scan,
            ):
                self.assertEqual(ZAP.run_internal(args), 2)
            scan.assert_not_called()

    def _run_fake_scan(self, internal: bool, alerts: list, exit_code: int = 0):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".zap").mkdir()
            (root / ".zap/web-rules.tsv").write_text("40018\tFAIL\tSQL Injection\n")
            output = root / "internal"
            output.mkdir()
            seen = []
            origin = profiles.INTERNAL_ORIGIN if internal else profiles.TRUENAS_ORIGIN

            def fake_run(command, **_kwargs):
                if command[:2] == ["docker", "run"]:
                    seen.append(copy.deepcopy(command))
                    work = Path(command[command.index("-v") + 1].split(":", 1)[0])
                    (work / "report.json").write_text(json.dumps({"site": [{"@name": origin, "alerts": alerts}]}))
                    return subprocess.CompletedProcess(command, exit_code)
                return subprocess.CompletedProcess(command, 0)

            with patch.dict(os.environ, ENV, clear=True), patch.object(ZAP, "ROOT", root), patch.object(ZAP.subprocess, "run", side_effect=fake_run):
                code = ZAP.scan("root", None if internal else ("fake-id", "fake-secret"), internal_network=NETWORK if internal else None, private_dir=output if internal else None)
            folder = output if internal else root / "reports/dast"
            return code, json.loads((folder / "root.json").read_text()), (folder / "root.min.json").exists(), seen[0]

    def test_internal_scan_reuses_zap_rules_and_never_exports_external_part(self):
        alert = {"pluginid": "40018", "riskcode": "3", "confidence": "2", "instances": []}
        code, result, minimized, command = self._run_fake_scan(True, [alert], 1)
        self.assertEqual(code, 1)
        self.assertFalse(minimized)
        self.assertEqual(result["dastProfile"]["profile"], "internal")
        self.assertEqual(result["alerts"][0]["pluginId"], 40018)
        self.assertEqual(command[command.index("--network") + 1], NETWORK)
        self.assertEqual(command[command.index("-c") + 1], "rules.tsv")
        self.assertIn("--pull=never", command)

    def test_external_429_is_incomplete_even_with_success_exit(self):
        alert = {"pluginid": "100000", "riskcode": "1", "confidence": "2", "instances": [{"evidence": "429"}]}
        code, result, _, command = self._run_fake_scan(False, [alert])
        self.assertEqual(code, 3)
        self.assertEqual(result["scanExitCode"], 0)
        self.assertEqual(result["coverageState"], "rate_limited")
        self.assertEqual(result["dastProfile"]["profile"], "external")
        self.assertEqual(command[command.index("--network") + 1], "bridge")

    def test_external_clean_report_keeps_legacy_output(self):
        code, result, minimized, _ = self._run_fake_scan(False, [])
        self.assertEqual(code, 0)
        self.assertTrue(minimized)
        self.assertEqual(result["coverageState"], "report_received")

    def test_internal_report_rejects_external_origin(self):
        with self.assertRaises(ValueError):
            ZAP.alert_summary({"site": [{"@name": profiles.TRUENAS_ORIGIN, "alerts": []}]}, origin=profiles.INTERNAL_ORIGIN)
