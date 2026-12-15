"""Offline regression tests for local model pairs and paid judge consent."""

import importlib.util
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("model_comparison_pairs", ROOT / "scripts/run-model-comparison.py")
RUNNER = importlib.util.module_from_spec(SPEC)
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    SPEC.loader.exec_module(RUNNER)


class ModelComparisonPairsContract(unittest.TestCase):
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
