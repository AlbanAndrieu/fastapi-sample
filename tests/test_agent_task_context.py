"""Dependency-free tests for the FastAPI local-first agent task router."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/agent-task-context.py"
spec = importlib.util.spec_from_file_location("fastapi_agent_context", SCRIPT)
router = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(router)


def call(repo: Path, *args: str) -> None:
    process = subprocess.run(
        ["git", *args],
        cwd=repo,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=6,
        check=False,
    )
    if process.returncode:
        raise AssertionError("synthetic git setup failed")


class RouterContracts(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="fastapi-agent-")
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        call(self.repo, "init", "-q", "-b", "master")
        (self.repo / "README.md").write_text("initial\n", encoding="utf-8")
        call(self.repo, "add", "README.md")
        call(self.repo, "-c", "user.name=Offline Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "baseline")
        call(self.repo, "switch", "-q", "-c", "fix/agent-ui")

    def test_infer_ui_only_and_one_narrow_check(self) -> None:
        path = self.repo / "nabla/api/assets/api-health-entry.js"
        path.parent.mkdir(parents=True)
        path.write_text("console.log('ui');\n", encoding="utf-8")
        with patch.object(router, "ROOT", self.repo):
            result = router.context("auto", 20)
        self.assertEqual(result["task"], "ui")
        self.assertEqual(result["firstCheck"], "just ui-quick")
        self.assertIn("local-first-quality", result["skills"])
        self.assertEqual(result["localGate"], "NOT_RUN")
        self.assertEqual(result["runtime"], "NOT_RUN")
        self.assertEqual(result["prState"], "NOT_CHECKED")

    def test_docs_only_use_local_link_check(self) -> None:
        path = self.repo / "docs/engineering-roadmap.md"
        path.parent.mkdir(parents=True)
        path.write_text("# Roadmap\n", encoding="utf-8")
        with patch.object(router, "ROOT", self.repo):
            result = router.context("auto", 10)
        self.assertEqual(result["task"], "docs")
        self.assertEqual(result["firstCheck"], "just docs-links")
        self.assertEqual(result["runtime"], "NOT_RUN")

    def test_agent_policy_change_keeps_quality_route(self) -> None:
        (self.repo / "AGENTS.md").write_text("# Agent policy\n", encoding="utf-8")
        with patch.object(router, "ROOT", self.repo):
            result = router.context("auto", 10)
        self.assertEqual(result["task"], "quality")
        self.assertEqual(result["firstCheck"], "just test-local-first")

    def test_mixed_docs_and_code_keep_code_gate(self) -> None:
        path = self.repo / "docs/engineering-roadmap.md"
        path.parent.mkdir(parents=True)
        path.write_text("# Roadmap\n", encoding="utf-8")
        code = self.repo / "nabla/api/assets/status.js"
        code.parent.mkdir(parents=True)
        code.write_text("export const status = true;\n", encoding="utf-8")
        with patch.object(router, "ROOT", self.repo):
            result = router.context("auto", 10)
        self.assertEqual(result["task"], "ui")
        self.assertEqual(result["firstCheck"], "just ui-quick")

    def test_compact_context_prioritizes_source_over_old_docs(self) -> None:
        for index in range(20):
            path = self.repo / "docs" / f"note-{index:02}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# Archived note\\n", encoding="utf-8")
        ui = self.repo / "nabla/api/assets/status.js"
        ui.parent.mkdir(parents=True, exist_ok=True)
        ui.write_text("export const ready = true;\\n", encoding="utf-8")
        with patch.object(router, "ROOT", self.repo):
            report = router.context("auto", 2)
        self.assertEqual(router.DEFAULT_MAX_PATHS, 12)
        self.assertEqual(report["task"], "ui")
        self.assertEqual(report["changedCount"], 21)
        self.assertEqual(report["changedPaths"][0], "nabla/api/assets/status.js")
        self.assertEqual(report["omittedPaths"], 19)

    def test_explicit_cloud_task_never_triggers_network(self) -> None:
        with patch.object(router, "ROOT", self.repo):
            with patch.object(router, "git", wraps=router.git) as mocked:
                result = router.context("cloud", 10)
        self.assertIn("fastapi-cloud", result["skills"])
        self.assertEqual(result["task"], "cloud")
        for call_args in mocked.call_args_list:
            command = call_args.args
            self.assertNotIn("fetch", command)
            self.assertNotIn("pull", command)
            self.assertNotIn("push", command)

    def test_truncated_paths_are_counted_not_misreported_as_full(self) -> None:
        for index in range(5):
            (self.repo / f"change-{index}.txt").write_text("x", encoding="utf-8")
        with patch.object(router, "ROOT", self.repo):
            result = router.context("quality", 2)
        self.assertEqual(result["changedCount"], 5)
        self.assertEqual(len(result["changedPaths"]), 2)
        self.assertEqual(result["omittedPaths"], 3)

    def test_original_secret_contents_not_printed(self) -> None:
        (self.repo / ".env.secrets").write_text("PRIVATE_CONTENT_NEVER_PRINT\n", encoding="utf-8")
        with patch.object(router, "ROOT", self.repo):
            with redirect_stdout(io.StringIO()) as stream:
                router.main(["--task", "ui", "--json"])
        self.assertNotIn("PRIVATE_CONTENT_NEVER_PRINT", stream.getvalue())
        self.assertEqual(json.loads(stream.getvalue())["firstCheck"], "just ui-quick")

    def test_unavailable_configured_base_has_no_fake_comparison(self) -> None:
        with patch.object(router, "ROOT", self.repo):
            with patch.dict(os.environ, {"QUALITY_BASE_REF": "refs/not-present"}):
                result = router.context("api", 3)
        self.assertEqual(result["baseState"], "NOT_RUN")
        self.assertEqual(result["prState"], "NOT_CHECKED")

    def test_unavailable_git_checkout_is_not_run(self) -> None:
        with tempfile.TemporaryDirectory(prefix="not-a-checkout-") as missing:
            with patch.object(router, "ROOT", Path(missing)):
                result = router.context("auto", 1)
        self.assertEqual(result["state"], "NOT_RUN")

    def test_default_offline_never_infers_lan_access(self) -> None:
        with patch.object(router, "ROOT", self.repo):
            with patch.dict(os.environ, {"AGENT_EXECUTION_MODE": "offline"}):
                result = router.context("truenas", 2)
        self.assertEqual(result["executionMode"], "offline")
        self.assertEqual(result["runtimeNext"], "NOT_RUN")

    def test_workstation_mode_only_suggests_runtime_not_executes_it(self) -> None:
        with patch.object(router, "ROOT", self.repo):
            with patch.dict(os.environ, {"AGENT_EXECUTION_MODE": "workstation"}, clear=True):
                with patch.object(router, "git", wraps=router.git) as mocked:
                    result = router.context("truenas", 2)
        self.assertEqual(result["executionMode"], "workstation")
        self.assertEqual(result["runtimeNext"], "bash scripts/agent-diagnostics.sh --runtime")
        for call_args in mocked.call_args_list:
            self.assertNotIn("fetch", call_args.args)

    def test_invalid_execution_mode_fails_closed(self) -> None:
        with patch.object(router, "ROOT", self.repo):
            with patch.dict(os.environ, {"AGENT_EXECUTION_MODE": "unknown"}):
                with self.assertRaisesRegex(ValueError, "AGENT_EXECUTION_MODE"):
                    router.context("quality", 2)

    def test_invalid_path_cap_fails_without_reading_repo(self) -> None:
        with patch.dict(os.environ, {"AGENT_CONTEXT_MAX_PATHS": "0"}):
            with redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    router.main(["--json"])
        self.assertEqual(error.exception.code, 2)

    def test_metrics_workstation_recommends_only_prometheus(self) -> None:
        with patch.object(router, "ROOT", self.repo):
            with patch.dict(os.environ, {"AGENT_EXECUTION_MODE": "workstation"}, clear=True):
                report = router.context("metrics", 5)
        self.assertEqual(report["executionMode"], "workstation")
        self.assertEqual(
            report["runtimeNext"],
            "bash scripts/agent-diagnostics.sh --metrics-lan",
        )
        self.assertEqual(report["runtime"], "NOT_RUN")

    def test_ci_codex_force_offline_without_network_detection(self) -> None:
        for sentinel in ("CI", "CODEX_HOME", "CODEX_THREAD_ID"):
            environment = {"AGENT_EXECUTION_MODE": "workstation", sentinel: "1"}
            self.assertEqual(router.execution_mode(environment), "offline")
        self.assertEqual(router.execution_mode({}), "offline")
        self.assertEqual(
            router.next_diagnostic("quality", "workstation"),
            "NOT_RUN",
        )

    def test_explicit_quality_routing_not_confused_with_runtime(self) -> None:
        with patch.object(router, "ROOT", self.repo):
            result = router.context("quality", 2)
        self.assertEqual(result["firstCheck"], "just test-local-first")
        self.assertNotIn("homelab-runtime-status", result["skills"])


if __name__ == "__main__":
    unittest.main()
