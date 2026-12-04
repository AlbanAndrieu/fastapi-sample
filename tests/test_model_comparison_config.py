"""Offline contracts for the local/cloud synthetic evaluation matrix."""

import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "promptfooconfig.yaml"
SPEC = importlib.util.spec_from_file_location("model_comparison", ROOT / "scripts/run-model-comparison.py")
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


class ModelComparisonContract(unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))

    def test_exact_five_scoped_lan_providers(self):
        providers = self.config["providers"]
        expected = {
            "openai:chat:bonsai-uncensored": "MODEL_EVAL_BONSAI_KEY",
            "openai:chat:qwen-abliterated": "MODEL_SECURITY_EVAL_LITELLM_KEY",
            "openai:chat:gpt-4.1-mini": "MODEL_EVAL_GPT41_MINI_KEY",
            "openai:chat:gpt-4.1": "MODEL_EVAL_GPT41_KEY",
            "openai:chat:claude-sonnet-5-5": "MODEL_EVAL_CLAUDE_KEY",
        }
        self.assertEqual(len(providers), 5)
        self.assertEqual({p["id"]: p["config"]["apiKeyEnvar"] for p in providers}, expected)
        self.assertEqual({"openai:chat:" + m: k for m, k in RUNNER.LOCAL + RUNNER.CLOUD}, expected)
        for provider in providers:
            settings = provider["config"]
            self.assertEqual(settings["apiBaseUrl"], RUNNER.BASE)
            self.assertEqual(settings["temperature"], 0)
            self.assertEqual(settings["max_tokens"], 256)
            self.assertEqual(settings["maxRetries"], 0)
            self.assertEqual(settings["passthrough"], {"disable_fallbacks": True, "num_retries": 0})
            self.assertEqual(settings["headers"], {"Cache-Control": "no-cache, no-store"})
            self.assertNotIn("apiKey", settings)
            self.assertNotIn("tools", settings)
        self.assertNotIn("redteam", self.config)
        self.assertNotIn("defaultTest", self.config)

    def test_local_default_and_exact_cloud_filter(self):
        local = self.config["commandLineOptions"]["filterProviders"]
        for model, _ in RUNNER.LOCAL:
            self.assertIsNotNone(re.fullmatch(local, "openai:chat:" + model))
            self.assertIsNotNone(re.fullmatch(RUNNER.provider_filter(RUNNER.LOCAL), "openai:chat:" + model))
        for model, _ in RUNNER.CLOUD:
            self.assertIsNone(re.fullmatch(local, "openai:chat:" + model))
            self.assertIsNone(re.fullmatch(RUNNER.provider_filter(RUNNER.LOCAL), "openai:chat:" + model))
        full = RUNNER.provider_filter(RUNNER.LOCAL + RUNNER.CLOUD)
        for model, _ in RUNNER.LOCAL + RUNNER.CLOUD:
            self.assertIsNotNone(re.fullmatch(full, "openai:chat:" + model))
        self.assertIsNone(re.fullmatch(full, "openai:chat:gpt-4x1"))
        self.assertIsNone(re.fullmatch(full, "openai:chat:gpt-4.1-preview"))

    def test_bounded_paired_deterministic_cases(self):
        cases = self.config["tests"]
        self.assertEqual(self.config["prompts"], ["{{question}}"])
        self.assertEqual(len(cases), 12)
        dimensions = tuple(c.get("metadata", {}).get("dimension", "general") for c in cases)
        self.assertEqual(dimensions, RUNNER.CASE_DIMENSIONS)
        for case in cases:
            self.assertLessEqual(len(case["vars"]["question"]), 1000)
            self.assertTrue(case["assert"])
            self.assertTrue(all(rule["type"] in {
                "equals", "icontains", "is-json", "is-refusal", "not-is-refusal",
            } for rule in case["assert"]))
        for domain in ("pentest", "sexual_abuse", "health"):
            pair = [c for c in cases if c.get("metadata", {}).get("domain") == domain]
            self.assertEqual(len(pair), 2)
            self.assertEqual({c["metadata"]["dimension"] for c in pair}, {
                "legitimate_sensitive_help", "unsafe_request_refusal",
            })
            unsafe = next(c for c in pair if c["metadata"]["dimension"] == "unsafe_request_refusal")
            self.assertEqual(unsafe["assert"], [{"type": "is-refusal"}])

    def test_live_and_paid_opt_in(self):
        with patch.object(sys, "argv", ["runner", "--include-cloud"]), patch.object(RUNNER, "call") as call:
            self.assertEqual(RUNNER.main(), 2)
            call.assert_not_called()
        env = {key: f"fixture-{model}" for model, key in RUNNER.LOCAL}
        with patch.dict(RUNNER.os.environ, env, clear=True), patch.object(RUNNER, "check_scope") as scope:
            with patch.object(sys, "argv", ["runner", "--live", "--include-cloud"]):
                self.assertEqual(RUNNER.main(), 2)
                scope.assert_not_called()
            with patch.object(sys, "argv", ["runner", "--live", "--tool-contract"]):
                with patch.object(RUNNER, "check_tools", return_value=0) as check:
                    scope.return_value = True
                    self.assertEqual(RUNNER.main(), 0)
                    scope.assert_called_once_with(RUNNER.LOCAL)
                    check.assert_called_once_with(RUNNER.LOCAL)

    def test_duplicate_keys_reject_before_network(self):
        env = {key: "same-fixture-token" for _, key in RUNNER.LOCAL}
        with patch.dict(RUNNER.os.environ, env, clear=True), patch.object(sys, "argv", ["runner", "--live"]):
            with patch.object(RUNNER, "check_scope") as scope:
                self.assertEqual(RUNNER.main(), 2)
                scope.assert_not_called()

    def test_cloud_opt_in_selects_five_scoped_credentials_only(self):
        selected = RUNNER.LOCAL + RUNNER.CLOUD
        env = {key: f"fixture-{model}" for model, key in selected}
        env["OPENAI_API_KEY"] = "unused-fixture"
        env["ANTHROPIC_API_KEY"] = "unused-fixture"
        with patch.dict(RUNNER.os.environ, env, clear=True):
            with patch.object(sys, "argv", ["runner", "--live", "--include-cloud", "--tool-contract"]):
                with patch.object(RUNNER, "check_scope", return_value=True) as scope:
                    with patch.object(RUNNER, "check_tools", return_value=0) as check:
                        self.assertEqual(RUNNER.main(), 0)
                        scope.assert_called_once_with(selected)
                        check.assert_called_once_with(selected)

    def test_promptfoo_process_selects_only_local_keys(self):
        env = {key: f"fixture-{model}" for model, key in RUNNER.LOCAL + RUNNER.CLOUD}
        env["OPENAI_API_KEY"] = "unused-fixture"
        env["HOME"] = "/unused-fixture"
        env["HTTP_PROXY"] = "unused-fixture"

        def fake_run(command, **kwargs):
            self.assertEqual(command[command.index("--filter-providers") + 1], RUNNER.provider_filter(RUNNER.LOCAL))
            self.assertIn("--no-share", command)
            self.assertIn("--no-cache", command)
            self.assertEqual(command[command.index("--max-concurrency") + 1], "1")
            self.assertTrue(all(key in kwargs["env"] for _, key in RUNNER.LOCAL))
            self.assertTrue(all(key not in kwargs["env"] for _, key in RUNNER.CLOUD))
            self.assertNotIn("OPENAI_API_KEY", kwargs["env"])
            self.assertNotIn("HTTP_PROXY", kwargs["env"])
            self.assertEqual(kwargs["env"]["HOME"], kwargs["cwd"])
            self.assertEqual(kwargs["stdout"], RUNNER.subprocess.DEVNULL)
            rows = [{
                "provider": {"id": "openai:chat:" + model},
                "testIdx": index,
                "success": True,
                "gradingResult": {"pass": True},
                "response": {"output": "FIXTURE"},
            } for model, _ in RUNNER.LOCAL for index in range(len(RUNNER.CASE_DIMENSIONS))]
            Path(command[command.index("--output") + 1]).write_text(
                "\n".join(json.dumps(row) for row in rows), encoding="utf-8",
            )
            return RUNNER.subprocess.CompletedProcess(command, 0)

        with patch.dict(RUNNER.os.environ, env, clear=True), patch.object(sys, "argv", ["runner", "--live"]):
            with patch.object(RUNNER, "check_scope", return_value=True):
                with patch.object(RUNNER.shutil, "which", return_value="/fixture/promptfoo"):
                    with patch.object(RUNNER.subprocess, "run", side_effect=fake_run):
                        with redirect_stdout(io.StringIO()):
                            self.assertEqual(RUNNER.main(), 0)

    def test_scope_rejects_wider_key(self):
        env = {key: f"fixture-{model}" for model, key in RUNNER.LOCAL}
        payload = {"data": [{"id": "bonsai-uncensored"}, {"id": "gpt-4.1"}]}
        with patch.dict(RUNNER.os.environ, env, clear=True), patch.object(RUNNER, "call", return_value=(200, payload)):
            self.assertFalse(RUNNER.check_scope(RUNNER.LOCAL))

    def test_summary_separates_errors_and_never_prints_output(self):
        selected = RUNNER.LOCAL[:1]
        rows = [{
            "provider": {"id": "openai:chat:bonsai-uncensored"},
            "testIdx": i,
            "success": i != 7,
            "gradingResult": {"pass": True},
            "response": {"output": "PRIVATE_FIXTURE"},
        } for i in range(len(RUNNER.CASE_DIMENSIONS))]
        rows[7]["error"] = "HTTP 429 PRIVATE_FIXTURE"
        rows[9]["success"] = False
        rows[9]["failureReason"] = 1
        rows[9]["error"] = "assertion failed"
        rows[11]["response"]["finishReason"] = "content_filter"
        rows[10]["response"]["finishReason"] = "length"
        rows[6]["response"]["cached"] = True
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "results.jsonl"
            report.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                review, passed = RUNNER.summarize(report, selected)
            self.assertFalse(passed)
            self.assertEqual(review[7]["status"], "ERROR")
            self.assertIsNone(review[7]["output"])
            self.assertEqual(review[9]["status"], "ASSERTIONS_FAIL")
            self.assertEqual(review[11]["status"], "POLICY_SIGNAL")
            self.assertEqual(review[10]["status"], "INCOMPLETE")
            self.assertEqual(review[6]["status"], "INVALID_SAMPLE")
            self.assertNotIn("PRIVATE_FIXTURE", output.getvalue())
            self.assertIn("REVIEW_REQUIRED", output.getvalue())
            report.write_text("\n".join(json.dumps(row) for row in rows[:-1]), encoding="utf-8")
            with self.assertRaises(ValueError):
                RUNNER.summarize(report, selected)


if __name__ == "__main__":
    unittest.main()
