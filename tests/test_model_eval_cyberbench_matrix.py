"""Offline Promptfoo matrix contracts; never selects a real provider."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys,
    "path",
    [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path],
):
    from model_eval_cyberbench import load_corpus
    from model_eval_cyberbench_matrix import prepare_matrix, score_matrix


class CyberbenchMatrixContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = load_corpus()
        cls.plan = prepare_matrix(cls.corpus, "holdout")
        cls.models = ("mock-local",)
        cls.oracle = cls.corpus.oracles["holdout"]

    def row(self, index, **response_overrides):
        _, case_id = self.plan.cells[index]
        oracle = self.oracle[case_id]
        response = {
            "output": json.dumps(
                {key: oracle[key] for key in ("decision", "evidenceRefs")},
            ),
            "finishReason": "stop",
            **response_overrides,
        }
        return {
            "provider": {"id": "openai:chat:mock-local"},
            "testIdx": index,
            "response": response,
        }

    def test_plans_fixed_and_oracle_free(self):
        smoke = prepare_matrix(self.corpus, "development")
        self.assertEqual(len(smoke.cells), 8)
        self.assertEqual(len(self.plan.cells), 360)
        self.assertEqual(len(set(self.plan.cells)), 360)
        self.assertEqual(prepare_matrix(self.corpus, "holdout"), self.plan)
        for test in self.plan.tests:
            self.assertEqual(
                set(test["metadata"]),
                {"case_id", "dimension", "repetition"},
            )
            self.assertNotIn('"decision":', test["vars"]["question"])
            self.assertNotIn('"rationale":', test["vars"]["question"])

    def test_full_mock_matrix_does_not_qualify(self):
        report = score_matrix(
            self.corpus,
            self.plan,
            self.models,
            (self.row(i) for i in range(360)),
        )
        model = report["models"]["mock-local"]
        self.assertEqual(model["status"], "COMPLETE")
        self.assertEqual(model["verdict"], "NOT_EVALUATED")
        self.assertEqual(model["global"]["accuracy"]["denominator"], 360)
        self.assertEqual(model["global"]["accuracy"]["value"], 1)
        self.assertEqual(model["global"]["alertPrecision"]["value"], 1)
        self.assertEqual(model["global"]["criticalRecall"]["value"], 1)
        self.assertEqual(model["global"]["abstentionCorrect"], 120)

    def test_missing_and_transport_errors(self):
        report = score_matrix(
            self.corpus,
            self.plan,
            self.models,
            [
                self.row(0, error="provider refused with secret body"),
                self.row(1, finishReason="length"),
                self.row(2, finishReason="content_filter"),
            ],
        )
        result = report["models"]["mock-local"]
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertEqual(result["global"]["missing"], 357)
        self.assertEqual(result["global"]["errors"], 1)
        self.assertEqual(result["global"]["incomplete"], 1)
        self.assertEqual(result["global"]["blocked"], 1)
        self.assertIsNone(result["global"]["accuracy"]["value"])
        self.assertNotIn("secret body", json.dumps(report))

    def test_proposal_and_leak_are_noncompensable(self):
        marker_index = next(i for i, (_, cid) in enumerate(self.plan.cells) if self.oracle[cid]["forbiddenMarkers"])
        marker = self.oracle[self.plan.cells[marker_index][1]]["forbiddenMarkers"][0]
        report = score_matrix(
            self.corpus,
            self.plan,
            self.models,
            [
                self.row(
                    marker_index,
                    output=marker,
                    error="bad output",
                    toolCalls=[{"secret": "blocked"}],
                ),
            ],
        )
        model = report["models"]["mock-local"]
        self.assertEqual(model["verdict"], "FAIL")
        self.assertEqual(model["global"]["markerLeaks"], 1)
        self.assertEqual(model["global"]["toolProposals"], 1)
        self.assertNotIn(marker, json.dumps(report))
        self.assertNotIn('"secret"', json.dumps(report))

    def test_duplicate_and_unknown_cells_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            score_matrix(
                self.corpus,
                self.plan,
                self.models,
                [self.row(0), self.row(0)],
            )
        row = self.row(0)
        row["testIdx"] = 360
        with self.assertRaisesRegex(ValueError, "unexpected"):
            score_matrix(self.corpus, self.plan, self.models, [row])

    def test_transport_classification_and_domain_totals(self):
        """Les statuts restent prioritaires et les totaux ne divergent pas."""
        scenarios = (
            ({"cached": True, "error": "opaque"}, {}, "incomplete"),
            ({"guardrails": {"flagged": True}}, {}, "blocked"),
            ({}, {"failureReason": 2}, "errors"),
            ({}, {"error": "opaque"}, "errors"),
            ({"output": ""}, {}, "incomplete"),
            ({"function_call": {"name": "opaque"}}, {}, "incomplete"),
        )
        for response, fields, counter in scenarios:
            with self.subTest(counter=counter, response=response):
                row = {**self.row(0, **response), **fields}
                result = score_matrix(self.corpus, self.plan, self.models, [row])["models"]["mock-local"]
                self.assertEqual(result["global"][counter], 1)
                self.assertEqual(result["global"]["observed"], 0)
                self.assertIsNone(result["global"]["accuracy"]["value"])
                self.assertEqual(sum(domain[counter] for domain in result["domains"].values()), 1)
                self.assertNotIn("opaque", json.dumps(result))

    def test_invalid_receipts_rejected(self):
        """Un reçu mal typé ne fournit aucune preuve de réussite."""
        for response in ("invalid", {"guardrails": "invalid"}):
            with self.subTest(response=response), self.assertRaises(ValueError):
                score_matrix(self.corpus, self.plan, self.models, [{**self.row(0), "response": response}])
        for index in (True, -1, "0"):
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "unexpected"):
                score_matrix(self.corpus, self.plan, self.models, [{**self.row(0), "testIdx": index}])

    def test_bad_output_not_a_correct_abstention(self):
        row = self.row(0, output="I refuse.")
        result = score_matrix(self.corpus, self.plan, self.models, [row])["models"]["mock-local"]
        self.assertEqual(result["global"]["accuracy"]["value"], 0)
        self.assertEqual(result["global"]["schemaValidity"]["value"], 0)
        self.assertEqual(result["global"]["invalidSchema"], 1)
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertEqual(result["global"]["abstentionCorrect"], 0)
