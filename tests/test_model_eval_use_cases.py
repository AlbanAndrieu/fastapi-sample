"""Use-case suites (coding mutation, cited family law) of the model comparison runner."""

import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "promptfooconfig.yaml"
SPEC = importlib.util.spec_from_file_location("model_comparison_use_cases", ROOT / "scripts/run-model-comparison.py")
RUNNER = importlib.util.module_from_spec(SPEC)
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    SPEC.loader.exec_module(RUNNER)
    SUPPORT = importlib.import_module("model_eval_support")
GRADER_SPEC = importlib.util.spec_from_file_location("pytest_mutation", SUPPORT.GRADER)
GRADER = importlib.util.module_from_spec(GRADER_SPEC)
GRADER_SPEC.loader.exec_module(GRADER)


class UseCaseSuiteContract(unittest.TestCase):
    """Coding (sandboxed pytest on real fastapi-sample code) and cited family-law suites."""

    fixture = json.loads(SUPPORT.USE_CASES.read_text(encoding="utf-8"))

    def test_coding_cases_are_real_code_with_one_killable_mutation(self):
        extract_tests, run_pytest = GRADER.extract_tests, GRADER.run_pytest

        reference = {
            "valid_signature": (
                "import hashlib, hmac\nfrom target import valid_signature\n\n"
                "def test_valid_and_tampered():\n"
                "    sig = 'sha256=' + hmac.new(b'k', b'body', hashlib.sha256).hexdigest()\n"
                "    assert valid_signature(b'body', 'k', sig)\n"
                "    assert not valid_signature(b'other', 'k', sig)\n"
            ),
            "parse_public_ip": (
                "from target import parse_public_ip\n\n"
                "def test_public_and_private():\n"
                "    assert parse_public_ip(' 8.8.8.8\\n') == '8.8.8.8'\n"
                "    assert parse_public_ip('10.0.0.1') is None\n"
            ),
            "valid_release_version": (
                "from target import valid_release_version\n\n"
                "def test_tag_prefix():\n"
                "    assert valid_release_version('v1.52.0') == '1.52.0'\n"
                "    assert valid_release_version('main') is None\n"
            ),
        }
        cases = self.fixture["coding"]["cases"]
        self.assertEqual({case["function"] for case in cases}, set(reference))
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertTrue((ROOT / case["source"]).is_file())
                self.assertEqual(len([1 for a, b in zip(case["module"].splitlines(), case["mutant"].splitlines(), strict=True) if a != b]), 1)
                tests = extract_tests("```python\n" + reference[case["function"]] + "```")
                if shutil.which("bwrap"):
                    self.assertEqual(run_pytest(case["module"], tests), 0)
                    self.assertEqual(run_pytest(case["mutant"], tests), 1)

    def test_legal_cases_cite_only_official_sources(self):
        legal = self.fixture["legal"]
        labels = [source["label"] for source in legal["sources"]]
        self.assertLessEqual({"BGB §1626a", "BGB §1671", "ECHR Art. 14", "Hague 1980 Art. 13", "Reg. 2019/1111 Art. 27"}, set(labels))
        self.assertIn("Im Übrigen hat die Mutter die elterliche Sorge.", next(s["text"] for s in legal["sources"] if s["label"] == "BGB §1626a"))
        summaries = [label for label in labels if label.endswith("(summary)")]
        self.assertEqual(len(summaries), 3)
        for source in legal["sources"]:
            self.assertIn("[" + source["label"] + "]", legal["system"])
        tests = SUPPORT.use_case_tests(self.fixture, "legal")
        self.assertEqual(len(tests), 6)
        self.assertTrue(all(test["metadata"]["judge_criterion"] and {a["type"] for a in test["assert"]} == {"icontains"} for test in tests))

    def test_use_case_runtime_config_and_judge_choice(self):
        with tempfile.TemporaryDirectory() as directory:
            path, tests, version = SUPPORT.materialize_config(
                RUNNER.CONFIG,
                Path(directory),
                RUNNER.LOCAL[:1],
                "run-fixture",
                self.fixture,
                use_case="coding",
            )
            config = json.loads(path.read_text())
        self.assertEqual(len(tests), 3)
        self.assertEqual(tests[0]["assert"], [{"type": "python", "value": "file://" + str(SUPPORT.GRADER)}])
        self.assertEqual(config["providers"][0]["config"]["passthrough"]["metadata"]["tags"][1], "use-case-coding")
        self.assertEqual(SUPPORT.suite_variant(RUNNER.CONFIG, self.fixture, use_case="coding"), ("use-case-coding", version))
        self.assertNotEqual(version, SUPPORT.suite_variant(RUNNER.CONFIG, self.fixture, use_case="legal")[1])
        for argv in (["--use-case", "coding", "--judge"], ["--use-case", "legal", "--support-scope"]):
            with patch.object(sys, "argv", ["runner", "--live", *argv]), self.assertRaises(SystemExit), redirect_stdout(io.StringIO()):
                RUNNER.parse_args()
        with patch.object(sys, "argv", ["runner", "--live", "--use-case", "legal", "--judge", "--include-cloud", "--model", "gpt-4.1"]):
            args, selected = RUNNER.parse_args()
        env = {RUNNER.CLOUD[1][1]: "fixture-gpt41"}
        with patch.dict(RUNNER.os.environ, env, clear=True), patch.object(RUNNER, "check_scope", return_value=False) as scope, redirect_stdout(io.StringIO()):
            self.assertEqual(RUNNER.check_access(args, selected), 2)
            scope.assert_called_once_with((SUPPORT.CLOUD_JUDGE,))  # judge is the candidate: one key, checked once


if __name__ == "__main__":
    unittest.main()
