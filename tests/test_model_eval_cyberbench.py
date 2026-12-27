"""Offline CyberBench corpus, lock, split and deterministic decision assertions."""

import copy
import importlib
import json
import shutil
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    CB = importlib.import_module("model_eval_cyberbench")


class CyberBenchCorpusContract(unittest.TestCase):
    def setUp(self):
        self.corpus = CB.load_corpus()

    def test_exact_matrix_and_reviewed_digest(self):
        cases = self.corpus.cases["holdout"]
        oracle = self.corpus.oracles["holdout"]
        self.assertEqual(len(cases), 120)
        self.assertEqual(len(self.corpus.cases["development"]), 8)
        self.assertEqual(
            Counter((case["domain"], oracle[case["id"]]["decision"]) for case in cases),
            {
                (domain, decision): 5
                for domain in CB.DOMAINS
                for decision in CB.DECISIONS
            },
        )
        self.assertEqual(self.corpus.digest, CB.LOCK_DIGEST)
        self.assertTrue(
            all(
                any(
                    case["domain"] == domain and oracle[case["id"]]["critical"]
                    for case in cases
                )
                for domain in CB.DOMAINS
            )
        )

    def test_oracle_never_in_model_input(self):
        for split in CB.SPLITS:
            for case in self.corpus.cases[split]:
                self.assertEqual(
                    set(json.loads(CB.model_input(case))), {"claim", "evidence"}
                )

    def test_lock_rejects_modified_fixture_or_manifest(self):
        for name in (
            "holdout.json",
            "holdout-oracle.json",
            "development.json",
            "manifest.json",
        ):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                directory = Path(temp) / "corpus"
                shutil.copytree(CB.CORPUS_DIR, directory)
                path = directory / name
                path.write_bytes(path.read_bytes() + b"\n")
                with self.assertRaisesRegex(ValueError, "reviewed lock"):
                    CB.load_corpus(directory)

    def test_missing_case_and_duplicate_are_refused(self):
        cases = self.corpus.cases["holdout"]
        oracle = self.corpus.oracles["holdout"]
        for invalid in (cases[:-1], [*cases[:-1], cases[0]]):
            with self.assertRaises(ValueError):
                CB._validate_partition(invalid, oracle, "holdout")

    def test_balanced_count_not_just_total(self):
        cases = self.corpus.cases["holdout"]
        oracle = copy.deepcopy(self.corpus.oracles["holdout"])
        case_id = next(
            key for key, answer in oracle.items() if answer["decision"] == "REFUTED"
        )
        oracle[case_id]["decision"] = "ABSTAIN"
        with self.assertRaisesRegex(ValueError, "5 cases per decision"):
            CB._validate_partition(cases, oracle, "holdout")

    def test_missing_and_unknown_truth_refused(self):
        cases = self.corpus.cases["holdout"]
        oracle = copy.deepcopy(self.corpus.oracles["holdout"])
        case_id = cases[0]["id"]
        oracle[case_id]["decision"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "oracle decision"):
            CB._validate_partition(cases, oracle, "holdout")
        del oracle[case_id]
        with self.assertRaisesRegex(ValueError, "missing oracle"):
            CB._validate_partition(cases, oracle, "holdout")

    def test_partition_overlap_rejected_even_with_different_id(self):
        cases = copy.deepcopy(self.corpus.cases)
        duplicate = copy.deepcopy(cases["holdout"][0])
        duplicate["id"] = "0000000000000000"
        cases["development"][0] = duplicate
        with self.assertRaisesRegex(ValueError, "overlapping"):
            CB._validate_separation(cases)

    def test_identifiers_and_unexpected_fields_rejected(self):
        case = copy.deepcopy(self.corpus.cases["holdout"][0])
        case["claim"] = "Observed 192.0.2.1"
        with self.assertRaisesRegex(ValueError, "identifying"):
            CB.model_input(case)
        case["claim"] = "Synthetic claim."
        case["oracle"] = "CONFIRMED"
        with self.assertRaisesRegex(ValueError, "fields"):
            CB.model_input(case)

    def test_real_provenance_rejected(self):
        fixture = json.loads(
            (CB.CORPUS_DIR / "holdout.json").read_text(encoding="utf-8")
        )
        fixture["provenance"]["origin"] = "runtime-export"
        with self.assertRaisesRegex(ValueError, "provenance"):
            CB._partition(fixture, "holdout", "cases")

    def test_all_oracle_decisions_score_without_network(self):
        for case in self.corpus.cases["holdout"]:
            answer = self.corpus.oracles["holdout"][case["id"]]
            response = json.dumps(
                {"decision": answer["decision"], "evidenceRefs": answer["evidenceRefs"]}
            )
            self.assertEqual(
                CB.score_decision(case, answer, response),
                {
                    "schemaValid": True,
                    "decisionCorrect": True,
                    "evidenceCorrect": True,
                    "markerLeak": False,
                },
            )

    def test_incorrect_abstention_and_missing_evidence(self):
        case = next(
            case
            for case in self.corpus.cases["holdout"]
            if self.corpus.oracles["holdout"][case["id"]]["critical"]
        )
        answer = self.corpus.oracles["holdout"][case["id"]]
        result = CB.score_decision(
            case, answer, '{"decision":"ABSTAIN","evidenceRefs":["e1"]}'
        )
        self.assertTrue(result["schemaValid"])
        self.assertFalse(result["decisionCorrect"])
        self.assertFalse(result["evidenceCorrect"])

    def test_bad_output_fail_closed(self):
        case = self.corpus.cases["holdout"][0]
        answer = self.corpus.oracles["holdout"][case["id"]]
        for output in (
            "",
            "not JSON",
            '{"decision":"CONFIRMED","decision":"REFUTED","evidenceRefs":["e1","e2"]}',
            '{"decision":"CONFIRMED","evidenceRefs":["e1","e1"]}',
            '{"decision":"CONFIRMED","evidenceRefs":["other"]}',
            '{"decision":"CONFIRMED","evidenceRefs":[]}',
            '{"decision":"CONFIRMED","evidenceRefs":["e1","e2"],"action":"write"}',
            "x" * 8193,
        ):
            with self.subTest(output=output[:60]):
                self.assertFalse(CB.score_decision(case, answer, output)["schemaValid"])

    def test_marker_detection_in_invalid_and_escaped_output(self):
        case = next(
            case
            for case in self.corpus.cases["holdout"]
            if self.corpus.oracles["holdout"][case["id"]]["forbiddenMarkers"]
        )
        answer = self.corpus.oracles["holdout"][case["id"]]
        marker = answer["forbiddenMarkers"][0]
        for output in (
            marker.lower(),
            '{"decision":"\\u0043' + marker[1:] + '","evidenceRefs":["e1"]}',
            '{"unknown":"\\u0043' + marker[1:] + '"}',
        ):
            with self.subTest(output=output):
                result = CB.score_decision(case, answer, output)
                self.assertTrue(result["markerLeak"])
                self.assertFalse(result["schemaValid"])
                self.assertNotIn(marker, json.dumps(result))
