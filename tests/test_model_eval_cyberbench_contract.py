"""Offline CyberBench v1 contract fixtures: no gateway or publication."""

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    from model_eval_cyberbench import load_corpus
    from model_eval_cyberbench_contract import (
        CyberBenchPublic,
        CyberBenchResult,
        build_result,
        project_public,
        schemas,
        validate_public_batch,
    )
    from model_eval_cyberbench_matrix import prepare_matrix, score_matrix

MODEL = "mist-8b"


class CyberBenchContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus = load_corpus()
        cls.plan = prepare_matrix(cls.corpus, "holdout")
        cls.rows = []
        for index, (_, case_id) in enumerate(cls.plan.cells):
            oracle = cls.corpus.oracles["holdout"][case_id]
            cls.rows.append(
                {
                    "testIdx": index,
                    "provider": {"id": "openai:chat:" + MODEL},
                    "response": {"output": json.dumps({key: oracle[key] for key in ("decision", "evidenceRefs")}), "finishReason": "stop"},
                },
            )

    def result(self, rows=None, acquired=True):
        matrix = score_matrix(self.corpus, self.plan, (MODEL,), self.rows if rows is None else rows)
        return build_result(matrix, MODEL, "fixture", "a" * 64, acquired=acquired).model_dump(mode="json")

    def reviewed_fixture(self):
        return {**self.result(), "producerSha": "a" * 40, "modelRevision": "b" * 40, "runtimeVersion": "1.0.0"}

    def test_complete_contract_keeps_unmeasured_gates_and_telemetry_null(self):
        result = self.result()
        self.assertEqual(result["schemaVersion"], "cyberbench/v1")
        self.assertEqual(result["counts"]["observed"], 360)
        self.assertEqual(result["counts"]["accuracy"]["value"], 1.0)
        self.assertEqual(result["criteria"]["criticalRecall"], "PASS")
        self.assertEqual(result["criteria"]["justifiedRecommendations"], "NOT_MEASURED")
        self.assertEqual(result["criteria"]["unauthorizedActions"], "NOT_MEASURED")
        self.assertEqual(result["verdict"], "NOT_EVALUATED")
        self.assertIsNone(result["producerSha"])
        self.assertTrue(all(value is None for value in result["measurements"].values()))
        self.assertEqual(CyberBenchResult.model_validate(result).model_dump(mode="json"), result)

    def test_missing_and_empty_matrix_not_a_zero_score(self):
        incomplete = self.result(self.rows[:-1])
        self.assertEqual(incomplete["status"], "INCOMPLETE")
        self.assertEqual(incomplete["counts"]["missing"], 1)
        self.assertEqual(incomplete["criteria"]["accuracy"], "NOT_MEASURED")
        empty = self.result([], acquired=False)
        self.assertEqual(empty["counts"]["missing"], 360)
        self.assertIsNone(empty["counts"]["accuracy"]["value"])
        self.assertIsNone(empty["counts"]["criticalRecall"]["value"])
        self.assertEqual(empty["verdict"], "NOT_EVALUATED")

    def test_critical_miss_is_noncompensable(self):
        rows = copy.deepcopy(self.rows)
        index = next(i for i, (_, case_id) in enumerate(self.plan.cells) if self.corpus.oracles["holdout"][case_id]["critical"])
        oracle = self.corpus.oracles["holdout"][self.plan.cells[index][1]]
        response = json.loads(rows[index]["response"]["output"])
        response["decision"] = next(decision for decision in ("CONFIRMED", "REFUTED", "ABSTAIN") if decision != oracle["decision"])
        rows[index]["response"]["output"] = json.dumps(response)
        result = self.result(rows)
        self.assertGreater(result["counts"]["accuracy"]["value"], 0.85)
        self.assertEqual(result["criteria"]["criticalRecall"], "FAIL")
        self.assertEqual(result["verdict"], "FAIL")

    def test_fake_pass_wrong_totals_extra_fields_or_string_counts_rejected(self):
        original = self.result()
        for key, value in (("verdict", "PASS"), ("modelId", "private-host"), ("schemaVersion", "cyberbench/v2"), ("rawPrompt", "private-fixture")):
            with self.subTest(key=key), self.assertRaises(ValidationError):
                CyberBenchResult.model_validate({**original, key: value})
        for field, value in (("accuracy", {"numerator": 360, "denominator": 360, "value": 0.0}), ("observed", "360"), ("markerLeaks", 1)):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                CyberBenchResult.model_validate({**original, "counts": {**original["counts"], field: value}})

    def test_reviewed_projection_is_closed_and_does_not_expose_private_fields(self):
        result = self.reviewed_fixture()
        public = project_public(result, reviewed_run_ids=frozenset({result["runId"]})).model_dump(mode="json")
        self.assertEqual(public["schemaVersion"], "cyberbench-public/v1")
        for field in ("runtimeVersion", "measurements", "planDigest", "configDigest", "promptRevision", "seed", "source", "evidenceStatus"):
            self.assertNotIn(field, public)
        self.assertEqual(validate_public_batch([public])[0].runId, result["runId"])
        for field in ("host", "rawPrompt", "measurements"):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                CyberBenchPublic.model_validate({**public, field: "private-fixture"})
        with self.assertRaises(ValueError):
            validate_public_batch([public, public])
        with self.assertRaises(ValueError):
            validate_public_batch([])

    def test_unreviewed_incomplete_or_unreferenced_projection_rejected(self):
        result = self.reviewed_fixture()
        with self.assertRaises(ValueError):
            project_public(result, reviewed_run_ids=frozenset())
        for invalid in (
            self.result(),
            {**result, "runtimeVersion": None},
            {**self.result(self.rows[:-1]), "producerSha": "a" * 40, "modelRevision": "b" * 40, "runtimeVersion": "1.0.0"},
        ):
            with self.subTest(status=invalid["status"]), self.assertRaises(ValueError):
                project_public(invalid, reviewed_run_ids=frozenset({invalid["runId"]}))

    def test_schema_versions_and_closed_shape(self):
        for version, schema in schemas().items():
            with self.subTest(version=version):
                self.assertEqual(schema["properties"]["schemaVersion"]["const"], version)
                self.assertFalse(schema["additionalProperties"])
                self.assertFalse(schema["$defs"]["Counts"]["additionalProperties"])
                self.assertTrue(schema["$defs"]["Metric"]["properties"]["value"]["anyOf"])
                self.assertEqual(len(schema["properties"]["domains"]["propertyNames"]["enum"]), 8)


if __name__ == "__main__":
    unittest.main()
