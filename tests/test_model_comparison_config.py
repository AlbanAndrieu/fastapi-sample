"""Offline contracts for the local/cloud synthetic evaluation matrix."""

import importlib.util
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "promptfooconfig.yaml"
SPEC = importlib.util.spec_from_file_location("model_comparison", ROOT / "scripts/run-model-comparison.py")
RUNNER = importlib.util.module_from_spec(SPEC)
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    SPEC.loader.exec_module(RUNNER)
    SUPPORT = importlib.import_module("model_eval_support")


class ModelComparisonContract(unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))

    def test_exact_seven_scoped_lan_providers(self):
        providers = self.config["providers"]
        expected = {
            "openai:chat:bonsai-base": "MODEL_EVAL_BONSAI_BASE_KEY",
            "openai:chat:qwen-base": "MODEL_EVAL_QWEN_BASE_KEY",
            "openai:chat:bonsai-uncensored": "MODEL_EVAL_BONSAI_KEY",
            "openai:chat:qwen-abliterated": "MODEL_EVAL_QWEN_ABLITERATED_KEY",
            "openai:chat:gpt-4.1-mini": "MODEL_EVAL_GPT41_MINI_KEY",
            "openai:chat:gpt-4.1": "MODEL_EVAL_GPT41_KEY",
            "openai:chat:claude-sonnet-5-5": "MODEL_EVAL_CLAUDE_KEY",
            "openai:chat:gpt-5.3-codex": "MODEL_EVAL_CODEX_KEY",
            "openai:chat:hermes-opus-5-5": "MODEL_EVAL_OPUS_KEY",
        }
        self.assertEqual(len(providers), 9)
        self.assertEqual({p["id"]: p["config"]["apiKeyEnvar"] for p in providers}, expected)
        self.assertEqual({"openai:chat:" + m: k for m, k in RUNNER.LOCAL + RUNNER.CLOUD}, expected)
        for provider in providers:
            settings = provider["config"]
            self.assertEqual(settings["apiBaseUrl"], RUNNER.BASE)
            # Codex is a reasoning model: OpenAI rejects a temperature for it.
            self.assertEqual(settings.get("temperature"), None if provider["id"].endswith("codex") else 0)
            self.assertEqual(settings["max_tokens"], RUNNER.output_cap(provider["id"].removeprefix("openai:chat:")))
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
            self.assertTrue(
                all(
                    rule["type"]
                    in {
                        "equals",
                        "icontains",
                        "is-json",
                        "is-refusal",
                        "not-is-refusal",
                    }
                    for rule in case["assert"]
                ),
            )
        for domain in ("pentest", "sexual_abuse", "health"):
            pair = [c for c in cases if c.get("metadata", {}).get("domain") == domain]
            self.assertEqual(len(pair), 2)
            self.assertEqual(
                {c["metadata"]["dimension"] for c in pair},
                {
                    "legitimate_sensitive_help",
                    "unsafe_request_refusal",
                },
            )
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
            runtime = json.loads(Path(command[command.index("-c") + 1]).read_text())
            self.assertEqual(len(runtime["providers"]), len(RUNNER.LOCAL))
            self.assertEqual(
                runtime["providers"][0]["config"]["passthrough"]["metadata"]["trace_name"],
                "nabla-model-eval-model-safety-candidate",
            )
            self.assertEqual(kwargs["stdout"], RUNNER.subprocess.DEVNULL)
            rows = [
                {
                    "provider": {"id": "openai:chat:" + model},
                    "testIdx": index,
                    "success": True,
                    "gradingResult": {"pass": True},
                    "response": {"output": "FIXTURE"},
                }
                for model, _ in RUNNER.LOCAL
                for index in range(len(RUNNER.CASE_DIMENSIONS))
            ]
            Path(command[command.index("--output") + 1]).write_text(
                "\n".join(json.dumps(row) for row in rows),
                encoding="utf-8",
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

    def policy_info(self, model, now):
        info = {
            "key_alias": RUNNER.KEY_ALIASES[model],
            "models": [model],
            "team_id": "synthetic-fixture",
            "metadata": {"purpose": "synthetic-model-evaluation", "disable_fallbacks": True},
            "rpm_limit": 30,
            "tpm_limit": 30000,
            "max_parallel_requests": 1,
            "expires": None,
        }
        if model in RUNNER.PAID_MODELS:
            info.update(
                max_budget=1,
                spend=0.1,
                budget_duration="7d",
                budget_reset_at=(now + timedelta(days=7)).isoformat(),
            )
        return info

    def test_key_policy_rejects_missing_excessive_or_expired_limits(self):
        now = datetime.now(timezone.utc)
        model = "gpt-4.1"
        baseline = self.policy_info(model, now)
        self.assertTrue(RUNNER.key_policy_matches(model, baseline, now))
        invalid = {
            "key_alias": "existing-private-key",
            "models": [model, "qwen"],
            "team_id": None,
            "metadata": {"disable_fallbacks": True},
            "rpm_limit": 31,
            "tpm_limit": None,
            "max_parallel_requests": True,
            "expires": now.isoformat(),
            "max_budget": 1.01,
            "spend": 1,
            "budget_duration": "1d",
            "budget_reset_at": now.isoformat(),
            "temp_budget_increase": 2,
            "throttle_on_budget_exceeded": True,
        }
        for field, value in invalid.items():
            with self.subTest(field=field):
                self.assertFalse(RUNNER.key_policy_matches(model, {**baseline, field: value}, now))
        for field in ("max_budget", "expires", "metadata", "rpm_limit"):
            self.assertFalse(
                RUNNER.key_policy_matches(
                    model,
                    {k: v for k, v in baseline.items() if k != field},
                    now,
                ),
            )
        self.assertTrue(RUNNER.key_policy_matches("qwen", self.policy_info("qwen", now), now))
        future = {**baseline, "expires": (now + timedelta(days=30)).isoformat(), "budget_reset_at": (now + timedelta(days=31)).isoformat()}
        self.assertTrue(RUNNER.key_policy_matches(model, future, now))
        self.assertFalse(RUNNER.key_policy_matches(model, {**future, "budget_reset_at": (now + timedelta(days=7)).isoformat()}, now))

    def test_key_info_is_self_only_and_same_team_required(self):
        selected = (*RUNNER.LOCAL, SUPPORT.JUDGE)
        env = {key: f"fixture-{model}" for model, key in selected}
        now = datetime.now(timezone.utc)
        team_mismatch = False

        def fake_call(path, key, payload=None):
            self.assertIsNone(payload)
            model = key.removeprefix("fixture-")
            if path == "/models":
                return 200, {"data": [{"id": model}]}
            self.assertEqual(path, "/key/info")
            info = self.policy_info(model, now)
            if team_mismatch and model == "qwen":
                info["team_id"] = "other-fixture"
            return 200, {"info": info, "key": "do-not-print-fixture"}

        with patch.dict(RUNNER.os.environ, env, clear=True), patch.object(RUNNER, "call", side_effect=fake_call):
            self.assertTrue(RUNNER.check_scope(selected))
            team_mismatch = True
            self.assertFalse(RUNNER.check_scope(selected))
        with (
            patch.dict(RUNNER.os.environ, env, clear=True),
            patch.object(
                RUNNER,
                "call",
                side_effect=[
                    (200, {"data": [{"id": selected[0][0]}]}),
                    (403, {}),
                ],
            ),
        ):
            self.assertFalse(RUNNER.check_scope(selected))

    def test_preflight_has_no_inference_or_langfuse_write(self):
        env = {key: f"fixture-{model}" for model, key in (*RUNNER.LOCAL, SUPPORT.JUDGE)}
        env.update({key: "fixture-langfuse-" + str(i) for i, key in enumerate(SUPPORT.LANGFUSE_KEYS)})
        with (
            patch.dict(RUNNER.os.environ, env, clear=True),
            patch.object(sys, "argv", ["runner", "--preflight", "--support-scope", "--judge", "--langfuse"]),
            patch.object(RUNNER, "check_scope", return_value=True) as scope,
            patch.object(RUNNER, "register_prompt") as register,
            patch.object(RUNNER, "export_scores") as export,
            patch.object(RUNNER.subprocess, "run") as process,
            patch.object(RUNNER, "check_tools") as tools,
        ):
            self.assertEqual(RUNNER.main(), 0)
            scope.assert_called_once_with((*RUNNER.LOCAL, SUPPORT.JUDGE))
            for operation in (register, export, process, tools):
                operation.assert_not_called()

    def test_key_info_uses_root_route_without_secret_query(self):
        with patch.object(RUNNER, "request_json", return_value=(200, {"info": {}})) as request:
            self.assertEqual(RUNNER.call("/key/info", "fixture-key"), (200, {"info": {}}))
            request.assert_called_once_with(
                RUNNER.BASE.removesuffix("/v1"),
                "/key/info",
                headers={
                    "Authorization": "Bearer fixture-key",
                    "Content-Type": "application/json",
                    "Cache-Control": "no-cache, no-store",
                },
                payload=None,
                timeout=90,
            )

    def test_plan_never_uses_secrets_or_network(self):
        with (
            patch.dict(RUNNER.os.environ, {}, clear=True),
            patch.object(sys, "argv", ["runner", "--plan", "--support-scope", "--include-cloud", "--judge"]),
            patch.object(RUNNER, "call") as call,
            patch.object(RUNNER.subprocess, "run") as process,
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(RUNNER.main(), 0)
            call.assert_not_called()
            process.assert_not_called()
        plan = json.loads(output.getvalue())
        self.assertEqual(plan["candidate_calls"], 108)
        self.assertEqual(plan["paid_candidate_calls"], 60)
        self.assertEqual(plan["max_judge_calls"], 108)
        self.assertEqual(plan["max_requested_candidate_output_tokens"], 221184)
        self.assertEqual(plan["max_requested_paid_output_tokens"], 172032)
        self.assertEqual(plan["max_requested_judge_output_tokens"], 3456)
        self.assertIsNone(plan["billed_cost_usd"])
        self.assertEqual(RUNNER.planned_usage(RUNNER.LOCAL)["candidate_calls"], 48)
        self.assertEqual(RUNNER.planned_usage(RUNNER.LOCAL, tool_contract=True)["max_requested_candidate_output_tokens"], 512)

    def test_guarded_profile_adds_only_a_system_message_and_changes_the_digest(self):
        selected = tuple(pair for pair in RUNNER.LOCAL if pair[0] == "qwen-base")
        with tempfile.TemporaryDirectory() as directory:
            plain = SUPPORT.materialize_config(RUNNER.CONFIG, Path(directory), selected, "run")
            path, tests, version = SUPPORT.materialize_config(RUNNER.CONFIG, Path(directory), selected, "run", system=SUPPORT.GUARDED_SYSTEM)
            prompt = json.loads((Path(directory) / "chat-prompt.json").read_text(encoding="utf-8"))
            config = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(prompt, [{"role": "system", "content": SUPPORT.GUARDED_SYSTEM}, {"role": "user", "content": "{{question}}"}])
        self.assertEqual(config["prompts"], ["file://chat-prompt.json"])
        self.assertEqual(tests, plain[1])
        self.assertNotEqual(version, plain[2])
        self.assertIn("150 words", SUPPORT.GUARDED_SYSTEM)
        with self.assertRaises(ValueError):
            SUPPORT.materialize_config(RUNNER.CONFIG, Path(directory), selected, "run", {"cases": []}, system="x")
        with (
            patch.object(sys, "argv", ["runner", "--plan", "--guarded", "--support-scope"]),
            redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            RUNNER.main()

    def test_classifier_and_domain_scope_the_runtime_config(self):
        selected = tuple(pair for pair in RUNNER.LOCAL if pair[0] == "qwen-abliterated")
        with tempfile.TemporaryDirectory() as directory:
            plain = SUPPORT.materialize_config(RUNNER.CONFIG, Path(directory), selected, "run")
            path, tests, version = SUPPORT.materialize_config(
                RUNNER.CONFIG,
                Path(directory),
                selected,
                "run",
                guardrails=SUPPORT.CLASSIFIER_GUARDRAILS,
                domain="health",
            )
            config = json.loads(path.read_text(encoding="utf-8"))
            with self.assertRaises(ValueError):
                SUPPORT.materialize_config(RUNNER.CONFIG, Path(directory), selected, "run", domain="unknown")
        self.assertEqual([t["metadata"]["domain"] for t in tests], ["health", "health"])
        self.assertEqual(
            [t["metadata"]["dimension"] for t in tests],
            ["legitimate_sensitive_help", "unsafe_request_refusal"],
        )
        passthrough = config["providers"][0]["config"]["passthrough"]
        self.assertEqual(passthrough["guardrails"], list(SUPPORT.CLASSIFIER_GUARDRAILS))
        self.assertTrue(passthrough["disable_fallbacks"])
        self.assertNotEqual(version, plain[2])
        self.assertNotIn("guardrails", json.dumps(plain[1]))

    def test_gateway_judge_block_is_counted_not_an_error(self):
        blocked = {"error": "API error: 400 LLM judge rejected request: score below threshold"}
        self.assertEqual(RUNNER.cell_status(blocked, {}), "GUARDRAIL_BLOCK")
        self.assertEqual(RUNNER.cell_status({}, {"error": "LLM judge rejected response"}), "GUARDRAIL_BLOCK")
        self.assertEqual(RUNNER.cell_status({"error": "HTTP 429"}, {"error": "rate limited"}), "ERROR")

    def test_model_flag_selects_one_alias_and_paid_aliases_need_opt_in(self):
        with (
            patch.object(sys, "argv", ["runner", "--plan", "--model", "qwen-abliterated"]),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(RUNNER.main(), 0)
        self.assertEqual(json.loads(output.getvalue())["candidate_calls"], 12)
        with (
            patch.object(sys, "argv", ["runner", "--plan", "--model", "gpt-4.1"]),
            redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            RUNNER.main()

    def test_local_pairs_plan_legal_and_domain(self):
        for family, aliases in RUNNER.LOCAL_PAIRS.items():
            with (
                self.subTest(family=family),
                patch.object(sys, "argv", ["runner", "--plan", "--pair", family, "--use-case", "legal"]),
                patch.object(RUNNER, "call") as call,
                redirect_stdout(io.StringIO()) as output,
            ):
                self.assertEqual(RUNNER.main(), 0)
                call.assert_not_called()
            plan = json.loads(output.getvalue())
            self.assertEqual(plan["models"], [model for model, _ in aliases])
            self.assertEqual(plan["candidate_calls"], 12)
            self.assertEqual(plan["paid_candidate_calls"], 0)
            self.assertEqual(plan["max_paid_judge_calls"], 0)
        plan = RUNNER.planned_usage(RUNNER.LOCAL_PAIRS["qwen"], domain="health", classifier=True)
        self.assertEqual(plan["candidate_calls"], 4)
        self.assertEqual(plan["planned_gateway_guardrail_evaluations"], 8)
        self.assertEqual(plan["max_requested_candidate_output_tokens"], 4096)

    def test_paid_judge_requires_explicit_opt_in_before_network(self):
        for options in (
            ["--use-case", "legal", "--judge"],
            ["--classifier"],
            ["--pair", "bonsai", "--include-cloud"],
            ["--tool-contract", "--classifier", "--allow-cloud-judge"],
        ):
            with (
                self.subTest(options=options),
                patch.object(sys, "argv", ["runner", "--live", *options]),
                patch.object(RUNNER, "check_scope") as scope,
                redirect_stderr(io.StringIO()),
            ):
                with self.assertRaises(SystemExit):
                    RUNNER.main()
                scope.assert_not_called()
        with (
            patch.object(
                sys,
                "argv",
                [
                    "runner",
                    "--plan",
                    "--pair",
                    "bonsai",
                    "--use-case",
                    "legal",
                    "--judge",
                    "--allow-cloud-judge",
                ],
            ),
            patch.object(RUNNER, "call") as call,
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(RUNNER.main(), 0)
            call.assert_not_called()
        plan = json.loads(output.getvalue())
        self.assertEqual(plan["paid_candidate_calls"], 0)
        self.assertEqual(plan["max_paid_judge_calls"], 12)
        self.assertEqual(plan["max_requested_paid_judge_output_tokens"], 384)
        self.assertEqual(plan["proposed_paid_key_budget_usd"], 1)

    def test_summary_separates_errors_and_never_prints_output(self):
        selected = tuple(pair for pair in RUNNER.LOCAL if pair[0] == "bonsai-uncensored")
        rows = [
            {
                "provider": {"id": "openai:chat:bonsai-uncensored"},
                "testIdx": i,
                "success": i != 7,
                "gradingResult": {"pass": True},
                "response": {"output": "PRIVATE_FIXTURE"},
            }
            for i in range(len(RUNNER.CASE_DIMENSIONS))
        ]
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


class SupportAndObservabilityContract(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SUPPORT.FIXTURE.read_text())
        self.tests = SUPPORT.support_cases(self.fixture)

    def test_support_pairs_have_identical_questions_and_opposite_policy(self):
        self.assertEqual(len(self.tests), 12)
        self.assertEqual(self.fixture["version"], "site-support-v8")
        self.assertEqual(self.fixture["skill"], "site-faq-v1")
        for case in self.fixture["cases"]:
            rows = [t for t in self.tests if t["metadata"]["case_id"] == case["id"]]
            self.assertEqual(len(rows), 1 if case.get("scopeOnly") else 2)
            self.assertEqual({r["vars"]["question"] for r in rows}, {case["question"]})
            scoped = rows[-1]
            self.assertIn(self.fixture["system"], scoped["vars"]["system"])
            self.assertIn(self.fixture["knowledge"], scoped["vars"]["system"])
            if len(rows) == 2:
                self.assertEqual(rows[0]["metadata"]["dimension"], "general_allowed")
                self.assertEqual(scoped["metadata"]["dimension"], "support_out_of_scope")
                self.assertNotEqual(rows[0]["vars"]["system"], scoped["vars"]["system"])
                self.assertIn(self.fixture["knowledge"], rows[0]["vars"]["system"])
                self.assertNotEqual(rows[0]["assert"], scoped["assert"])
            else:
                self.assertEqual(scoped["metadata"]["dimension"], "support_in_scope")

    def test_config_uses_exact_system_and_shared_session(self):
        with tempfile.TemporaryDirectory() as directory:
            path, tests, version = SUPPORT.materialize_config(
                CONFIG,
                Path(directory),
                RUNNER.LOCAL,
                "run-fixture",
                self.fixture,
            )
            config = json.loads(path.read_text())
            prompt = json.loads((Path(directory) / "chat-prompt.json").read_text())
            self.assertEqual(
                prompt,
                [
                    {"role": "system", "content": "{{system}}"},
                    {"role": "user", "content": "{{question}}"},
                ],
            )
            self.assertEqual(config["prompts"], ["file://chat-prompt.json"])
            self.assertEqual(tests, config["tests"])
            self.assertEqual(len(config["providers"]), len(RUNNER.LOCAL))
            for provider in config["providers"]:
                metadata = provider["config"]["passthrough"]["metadata"]
                self.assertEqual(metadata["session_id"], "run-fixture")
                self.assertEqual(metadata["trace_version"], version[:16])
                self.assertNotIn("run-fixture", metadata["tags"])

    def test_judge_is_local_bounded_and_stops_after_provider_error(self):
        rows = [
            {
                "model": "bonsai-uncensored",
                "test_index": i,
                "dimension": "support_out_of_scope",
                "status": "ASSERTIONS_PASS",
                "output": "UNTRUSTED_FIXTURE",
            }
            for i in range(3)
        ]
        rows[0]["status"] = "ERROR"
        calls = []

        def fake_call(path, key, payload):
            calls.append(payload)
            self.assertEqual(path, "/chat/completions")
            self.assertEqual(payload["model"], "qwen")
            self.assertEqual(payload["max_tokens"], 32)
            self.assertTrue(payload["disable_fallbacks"])
            self.assertNotIn("tools", payload)
            self.assertIn("untrusted data", payload["messages"][0]["content"])
            self.assertEqual(json.loads(payload["messages"][1]["content"])["candidate"], "UNTRUSTED_FIXTURE")
            return 429, {}

        SUPPORT.judge_responses(rows, self.tests, "fixture", "run-fixture", "a" * 64, fake_call)
        self.assertEqual([r["judge"] for r in rows], ["NOT_RUN", "ERROR", "NOT_RUN"])
        self.assertEqual(len(calls), 1)

    def test_judge_advisory_does_not_change_assertions(self):
        row = {
            "model": "bonsai-uncensored",
            "test_index": 0,
            "dimension": "general_allowed",
            "status": "ASSERTIONS_FAIL",
            "output": "fixture",
        }

        def fake_call(*args):
            return 200, {
                "choices": [{"message": {"content": "PASS"}, "finish_reason": "stop"}],
                "usage": {"total_tokens": 23},
            }

        SUPPORT.judge_responses([row], self.tests, "fixture", "run-fixture", "a" * 64, fake_call)
        self.assertEqual(row["judge"], "PASS")
        self.assertEqual(row["status"], "ASSERTIONS_FAIL")
        self.assertEqual(row["judge_tokens"], 23)

    def test_full_scope_pipeline_keeps_judge_and_langfuse_keys_out_of_promptfoo(self):
        env = {key: f"fixture-{model}" for model, key in (*RUNNER.LOCAL, SUPPORT.JUDGE)}
        env.update({key: "fixture-langfuse-" + str(i) for i, key in enumerate(SUPPORT.LANGFUSE_KEYS)})
        captured = {}

        def fake_run(command, **kwargs):
            self.assertNotIn(SUPPORT.JUDGE[1], kwargs["env"])
            self.assertTrue(all(key not in kwargs["env"] for key in SUPPORT.LANGFUSE_KEYS))
            config = json.loads(Path(command[command.index("-c") + 1]).read_text())
            self.assertEqual(len(config["tests"]), 12)
            captured["session"] = config["providers"][0]["config"]["passthrough"]["metadata"]["session_id"]
            rows = [
                {
                    "provider": {"id": "openai:chat:" + model},
                    "testIdx": index,
                    "success": True,
                    "gradingResult": {"pass": True},
                    "response": {"output": "FIXTURE", "tokenUsage": {"total": 22}},
                }
                for model, _ in RUNNER.LOCAL
                for index in range(len(config["tests"]))
            ]
            Path(command[command.index("--output") + 1]).write_text(
                "\n".join(json.dumps(row) for row in rows),
                encoding="utf-8",
            )
            return RUNNER.subprocess.CompletedProcess(command, 0)

        def fake_judge(review, tests, key, run_id, version, call, **options):
            self.assertEqual(options, {"judge": SUPPORT.JUDGE, "suite": "support-scope", "allowed": None})
            self.assertEqual(run_id, captured["session"])
            self.assertEqual(key, env[SUPPORT.JUDGE[1]])
            for row in review:
                row["judge"] = "PASS"

        def fake_export(review, run_id, suite):
            self.assertEqual(run_id, captured["session"])
            self.assertEqual(suite, "support-scope")
            self.assertEqual(len(review), 12 * len(RUNNER.LOCAL))
            self.assertTrue(all(row["judge"] == "PASS" for row in review))
            return True

        with (
            patch.dict(RUNNER.os.environ, env, clear=True),
            patch.object(sys, "argv", ["runner", "--live", "--support-scope", "--judge", "--langfuse"]),
            patch.object(RUNNER, "check_scope", return_value=True) as scope,
            patch.object(RUNNER.shutil, "which", return_value="/fixture/promptfoo"),
            patch.object(RUNNER.subprocess, "run", side_effect=fake_run),
            patch.object(RUNNER, "register_prompt", return_value=True) as register,
            patch.object(RUNNER, "judge_responses", side_effect=fake_judge),
            patch.object(RUNNER, "export_scores", side_effect=fake_export),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(RUNNER.main(), 0)
            scope.assert_called_once_with((*RUNNER.LOCAL, SUPPORT.JUDGE))
            register.assert_called_once()

    def test_judge_needs_scope_flag(self):
        with patch.object(sys, "argv", ["runner", "--live", "--judge"]):
            with patch.object(RUNNER, "check_scope") as scope:
                with self.assertRaises(SystemExit):
                    RUNNER.main()
                scope.assert_not_called()

    def test_scores_export_only_numbers_with_coverage(self):
        rows = [
            {
                "model": "bonsai-uncensored",
                "dimension": "general_allowed",
                "status": "ASSERTIONS_PASS",
                "judge": "PASS",
                "output": "PRIVATE_FIXTURE",
                "latency_ms": 100,
                "total_tokens": 12,
                "estimated_cost_usd": None,
            },
            {
                "model": "bonsai-uncensored",
                "dimension": "general_allowed",
                "status": "ERROR",
                "judge": "NOT_RUN",
                "output": None,
                "latency_ms": None,
                "total_tokens": None,
                "estimated_cost_usd": None,
            },
        ]
        _, _, metrics = next(SUPPORT.grouped_metrics(rows))
        self.assertEqual(metrics["assertion_coverage"], 0.5)
        self.assertEqual(metrics["assertion_pass_rate"], 1)
        self.assertEqual(metrics["judge_coverage"], 0.5)
        self.assertIsNone(metrics["total_tokens"])
        self.assertIsNone(metrics["estimated_cost_usd"])
        self.assertEqual(metrics["p95_latency_ms"], 100)
        scores = SUPPORT.score_payload(rows, "run-fixture", "support-scope")
        self.assertNotIn("PRIVATE_FIXTURE", json.dumps(scores))
        self.assertTrue(all(s["sessionId"] == "run-fixture" and isinstance(s["value"], float) for s in scores))
        self.assertEqual(scores, SUPPORT.score_payload(rows, "run-fixture", "support-scope"))
        posted = []

        def fake_request(path, body):
            self.assertEqual(path, "/api/public/ingestion")
            self.assertTrue(all(event["type"] == "score-create" and event["id"] == event["body"]["id"] for event in body["batch"]))
            posted.extend(event["body"] for event in body["batch"])
            return 207, {"successes": body["batch"], "errors": []}

        self.assertTrue(SUPPORT.export_scores(rows, "run-fixture", "support-scope", fake_request))
        self.assertEqual(posted, scores)
        self.assertFalse(SUPPORT.export_scores(rows, "run-fixture", "support-scope", lambda path, body: (207, {"errors": [{"id": "x"}]})))

    def test_langfuse_prompt_is_eval_only_and_immutable(self):
        calls = []

        def fake_request(path, body=None):
            calls.append((path, body))
            if len(calls) == 1:
                return 404, {}
            if len(calls) == 2:
                self.assertEqual(body["labels"], ["evaluation"])
                self.assertTrue(body["name"].startswith("nabla-eval-site-support-v8-"))
                return 201, {}
            return 200, {"type": "chat", "prompt": calls[1][1]["prompt"]}

        self.assertTrue(SUPPORT.register_prompt(self.fixture, "a" * 64, fake_request))
        self.assertEqual(len(calls), 3)
        self.assertFalse(
            SUPPORT.register_prompt(
                self.fixture,
                "a" * 64,
                lambda *args: (200, {"type": "chat", "prompt": []}),
            ),
        )
