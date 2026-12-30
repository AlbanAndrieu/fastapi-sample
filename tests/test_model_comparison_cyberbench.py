"""Offline CyberBench profile and shared-runner regression tests."""

import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("model_comparison_cyberbench", ROOT / "scripts/run-model-comparison.py")
RUNNER = importlib.util.module_from_spec(SPEC)
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    SPEC.loader.exec_module(RUNNER)
    from model_eval_cyberbench import load_corpus
    from model_eval_cyberbench_matrix import SYSTEM, prepare_matrix
    from model_eval_cyberbench_profile import SPECIALIZED, _read_receipts, materialize_profile, run_profile


class CyberBenchProfileContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = load_corpus()

    def cli(self, options):
        with patch.object(sys, "argv", ["runner", *options]), patch.object(RUNNER, "call") as call, redirect_stdout(io.StringIO()) as output:
            result = RUNNER.main()
            call.assert_not_called()
        return result, json.loads(output.getvalue())

    def test_plan_smoke_and_holdout_no_network_or_credentials(self):
        for profile, count in (("smoke", 8), ("holdout", 368)):
            with self.subTest(profile=profile), patch.dict(RUNNER.os.environ, {}, clear=True):
                code, plan = self.cli(["--plan", "--cyberbench", profile, "--model", "mist-8b"])
                self.assertEqual(code, 0)
                self.assertEqual(plan["candidate_calls"], count)
                self.assertEqual(plan["paid_candidate_calls"], 0)
                self.assertIsNone(plan["billed_cost_usd"])
                self.assertEqual(plan["qualification"], "NOT_EVALUATED")
                self.assertEqual(plan["datasetDigest"], self.corpus.digest)
        _, all_local = self.cli(["--plan", "--cyberbench", "smoke"])
        self.assertEqual(set(all_local["models"]), {model for model, _ in RUNNER.LOCAL + SPECIALIZED})
        _, cloud = self.cli(["--plan", "--cyberbench", "holdout", "--include-cloud", "--model", "gpt-4.1-mini"])
        self.assertEqual(cloud["paid_candidate_calls"], 368)

    def test_incompatible_paid_and_live_options_rejected_before_access(self):
        for options in (
            ["--live", "--cyberbench", "holdout"],
            ["--preflight", "--cyberbench", "smoke"],
            ["--plan", "--cyberbench", "smoke", "--model", "gpt-4.1"],
            ["--plan", "--cyberbench", "smoke", "--include-cloud", "--model", "gpt-6-astra"],
            ["--plan", "--cyberbench", "smoke", "--judge"],
            ["--offline-mcp", "--cyberbench", "smoke"],
            ["--plan", "--cyberbench", "smoke", "--use-case", "legal"],
            ["--plan", "--model", "mist-8b"],
        ):
            with self.subTest(options=options), patch.object(sys, "argv", ["runner", *options]), patch.object(RUNNER, "check_scope") as scope, redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    RUNNER.main()
                scope.assert_not_called()

    def test_live_requires_dedicated_key_and_preflight(self):
        with (
            patch.object(sys, "argv", ["runner", "--live", "--cyberbench", "smoke", "--model", "mist-8b"]),
            patch.dict(RUNNER.os.environ, {}, clear=True),
            patch.object(RUNNER, "check_scope") as scope,
            patch.object(RUNNER, "run_promptfoo") as run,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(RUNNER.main(), 2)
            scope.assert_not_called()
            run.assert_not_called()
        with (
            patch.object(sys, "argv", ["runner", "--live", "--cyberbench", "smoke", "--model", "mist-8b"]),
            patch.dict(RUNNER.os.environ, {"MODEL_EVAL_MIST_8B_KEY": "synthetic-fake-key"}, clear=True),
            patch.object(RUNNER, "check_scope", return_value=False) as scope,
            patch.object(RUNNER, "run_promptfoo") as run,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(RUNNER.main(), 2)
            scope.assert_called_once_with(SPECIALIZED[:1])
            run.assert_not_called()

    def test_materialized_profile_is_strict_and_no_oracle_or_tools(self):
        matrix = prepare_matrix(self.corpus, "holdout")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path, digest = materialize_profile(RUNNER.CONFIG, root, matrix, SPECIALIZED[-1:], RUNNER.BASE, RUNNER.output_cap)
            config = json.loads(path.read_text())
            provider = config["providers"][0]["config"]
            self.assertEqual(len(config["tests"]), 360)
            self.assertEqual(provider["apiKeyEnvar"], SPECIALIZED[-1][1])
            self.assertEqual(provider["max_tokens"], 4096)
            self.assertEqual(provider["passthrough"], {"disable_fallbacks": True, "num_retries": 0})
            self.assertNotIn("temperature", provider)
            self.assertNotIn("tools", provider)
            self.assertNotIn("defaultTest", config)
            self.assertNotIn("oracle", path.read_text().lower())
            prompt = json.loads((root / "chat-prompt.json").read_text())
            self.assertEqual(prompt, [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "{{question}}"}])
            self.assertTrue(all(not test["vars"]["question"].startswith(SYSTEM) for test in config["tests"]))
            self.assertEqual(len(digest), 64)

    def simulated(self, fail=None):
        calls = []

        def execute(config, directory, env, report, delay, timeout):
            tests = json.loads(config.read_text())["tests"]
            calls.append(len(tests))
            self.assertEqual(env["HOME"], str(directory))
            self.assertEqual(env["PROMPTFOO_CONFIG_DIR"], str(directory))
            self.assertEqual(delay, 15000)
            self.assertGreater(timeout, 0)
            split = "development" if len(tests) == 8 else "holdout"
            assert len(tests) in (8, 360)
            rows = []
            for index, test in enumerate(tests):
                oracle = self.corpus.oracles[split][test["metadata"]["case_id"]]
                answer = json.dumps({key: oracle[key] for key in ("decision", "evidenceRefs")})
                rows.append({"testIdx": index, "provider": {"id": "openai:chat:mist-8b"}, "response": {"output": answer, "finishReason": "stop"}})
            if fail == "missing":
                rows.pop()
            elif fail == "proposal":
                rows[0]["response"]["toolCalls"] = [{"name": "fixture-action"}]
            elif fail == "schema":
                rows[0]["response"]["output"] = "not json"
            elif fail == "no-report":
                return 1
            report.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
            return 1 if fail == "process" else 0

        return calls, execute

    def test_duplicate_receipt_json_keys_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "results.jsonl"
            report.write_text('{"provider":{"id":"openai:chat:mist-8b"},"testIdx":0,"testIdx":1}\n')
            with self.assertRaisesRegex(ValueError, "duplicate receipt key"):
                _read_receipts(report)

    def test_live_cli_uses_same_transport_and_discards_temporary_files(self):
        calls, simulate = self.simulated()
        directories = []

        def execute(binary, selected, config, directory, env, report, delay, timeout):
            self.assertEqual(binary, "/mock/promptfoo")
            self.assertEqual(selected, SPECIALIZED[:1])
            self.assertEqual(env["MODEL_EVAL_MIST_8B_KEY"], "synthetic-fake-key")
            self.assertNotIn("UNRELATED_KEY", env)
            directories.append(Path(directory))
            return simulate(config, directory, env, report, delay, timeout)

        with (
            patch.object(sys, "argv", ["runner", "--live", "--cyberbench", "holdout", "--model", "mist-8b"]),
            patch.dict(RUNNER.os.environ, {"MODEL_EVAL_MIST_8B_KEY": "synthetic-fake-key", "UNRELATED_KEY": "never-pass"}, clear=True),
            patch.object(RUNNER, "check_scope", return_value=True),
            patch.object(RUNNER, "promptfoo_binary", return_value="/mock/promptfoo"),
            patch.object(RUNNER, "execute_promptfoo", side_effect=execute),
            patch.object(RUNNER, "call") as call,
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(RUNNER.main(), 0)
            call.assert_not_called()
        self.assertEqual(calls, [8, 360])
        self.assertTrue(all(not path.exists() for path in directories))
        self.assertNotIn("synthetic-fake-key", output.getvalue())

    def test_smoke_gates_holdout_and_receipts_remain_private(self):
        for fail in ("missing", "proposal", "schema", "no-report", "process", None):
            with self.subTest(fail=fail), redirect_stdout(io.StringIO()) as output:
                calls, execute = self.simulated(fail)
                code = run_profile("holdout", SPECIALIZED[:1], RUNNER.CONFIG, RUNNER.BASE, RUNNER.output_cap, {}, execute, "synthetic-run")
                self.assertEqual(calls, [8] if fail else [8, 360])
                self.assertEqual(code, 1 if fail and fail != "no-report" else 2 if fail else 0)
                receipt = output.getvalue()
                self.assertNotIn("evidenceRefs", receipt)
                self.assertNotIn("fixture-action", receipt)
                self.assertNotIn('"qualification": "PASS"', receipt)
                for line in receipt.splitlines():
                    result = json.loads(line)["result"]
                    self.assertEqual(result["schemaVersion"], "cyberbench/v1")
                    self.assertNotEqual(result["verdict"], "PASS")
                if fail in ("proposal", "schema"):
                    self.assertIn('"qualification": "FAIL"', receipt)


if __name__ == "__main__":
    unittest.main()
