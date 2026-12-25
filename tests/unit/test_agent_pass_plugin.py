"""Contrats hermétiques de l'adaptateur FastAPI, sans accès runtime."""

import importlib.util
import json
from pathlib import Path
import subprocess
import shutil
import tempfile
import sys
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[2] / "scripts/agent_plugins/fastapi_roadmap.py"
SPEC = importlib.util.spec_from_file_location("fastapi_roadmap_plugin", SOURCE)
PLUGIN = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PLUGIN)


def roadmap(status="CODED", extra=""):
    return f"## P0 — Priorités\n| H05 | {status} | {extra} |\n| H17 | CODED | preuve |\n"


def request(text, phase="collect"):
    return {
        "schema": PLUGIN.SCHEMA,
        "plugin": PLUGIN.PLUGIN,
        "repo": PLUGIN.REPO,
        "phase": phase,
        "head": "a" * 40,
        "base": "b" * 40,
        "mode": "offline",
        "sources": {PLUGIN.SOURCE: text},
    }


class FastapiPlugin(unittest.TestCase):
    def test_priority_and_positive_acceptance(self):
        for status, expected in (("CODED", "H05"), ("ACCEPTED", "H17")):
            result = PLUGIN.response(request(roadmap(status)))
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["candidates"][0]["id"], expected)

    def test_no_false_accepted(self):
        for status, extra in (
            ("NOT ACCEPTED", ""),
            ("NOT_RUN", "historique ACCEPTED"),
            ("CODED ; réception ACCEPTED à vérifier", ""),
        ):
            self.assertEqual(PLUGIN.response(request(roadmap(status, extra)))["candidates"][0]["id"], "H05")

    def test_missing_duplicate_reversed_rows_block(self):
        for text in (
            "",
            "## P0 — Priorités\n| H17 | CODED | preuve |",
            roadmap() + "| H05 | ACCEPTED | preuve |",
            "## P0 — Priorités\n| H17 | CODED | preuve |\n| H05 | CODED | preuve |",
        ):
            self.assertEqual(PLUGIN.response(request(text))["status"], "BLOCKED")

    def test_other_rows_cannot_advance_priority(self):
        text = roadmap() + "## Historique\n| H05 | ACCEPTED | ancienne preuve |"
        self.assertEqual(PLUGIN.response(request(text))["candidates"][0]["id"], "H05")

    def test_all_phases_and_exact_sha(self):
        for phase, check in (("validate", "priority-order"), ("evidence", "roadmap-source")):
            req = request(roadmap(), phase)
            result = PLUGIN.response(req)
            self.assertEqual(result["head"], req["head"])
            self.assertEqual(result["base"], req["base"])
            self.assertEqual(result["candidates"], [])
            self.assertEqual(result["checks"][0]["id"], check)

    def test_cli_and_invalid_requests(self):
        result = subprocess.run(
            [sys.executable, "-I", "-S", str(SOURCE)],
            input=json.dumps(request(roadmap())),
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(json.loads(result.stdout)["status"], "PASS")
        for raw in ("{}", "[]", "not-json", "x" * 65537, json.dumps(dict(request(roadmap()), mode="workstation"))):
            p = subprocess.run(
                [sys.executable, "-I", "-S", str(SOURCE)],
                input=raw,
                check=False,
                text=True,
                capture_output=True,
            )
            self.assertEqual(p.returncode, 2)
            self.assertEqual(p.stdout, "")

    def test_native_priority_subset_parity(self):
        native_spec = importlib.util.spec_from_file_location(
            "native_triage",
            SOURCE.parents[1] / "agent-pass-triage.py",
        )
        native = importlib.util.module_from_spec(native_spec)
        native_spec.loader.exec_module(native)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs").mkdir()
            (root / "scripts/agent_plugins").mkdir(parents=True)
            shutil.copy2(SOURCE, root / "scripts/agent_plugins/fastapi_roadmap.py")
            with (
                patch.object(native, "ROOT", root),
                patch.object(native, "pr_state", return_value=("NONE", None)),
                patch.object(native, "master_state", return_value="GREEN"),
            ):
                for text in (
                    roadmap("CODED"),
                    roadmap("ACCEPTED"),
                    roadmap("NOT ACCEPTED"),
                    roadmap("CODED", "historique ACCEPTED"),
                    roadmap() + "## Historique\n| H05 | ACCEPTED | ancienne preuve |",
                ):
                    (root / PLUGIN.SOURCE).write_text(text)
                    result = PLUGIN.response(request(text))
                    # Le plugin expose la priorité de réception ; le moteur
                    # autonome ne doit jamais la transformer en accès runtime.
                    self.assertEqual(PLUGIN.facts(text)[0], result["candidates"][0]["id"])
                    with patch.object(native, "next_code_task", return_value=None):
                        self.assertEqual(native.selection("fixture")[0], "IMPROVEMENT")
                    with patch.object(native, "next_code_task", return_value=("fixture", "1.1")):
                        self.assertEqual(native.selection("fixture")[0], "CODE")
                for text in ("", roadmap() + "| H05 | ACCEPTED | doublon |"):
                    (root / PLUGIN.SOURCE).write_text(text)
                    self.assertEqual(native.selection("fixture")[0], "ROADMAP_EVIDENCE")
                    self.assertEqual(PLUGIN.response(request(text))["status"], "BLOCKED")

    def test_actual_roadmap(self):
        text = (SOURCE.parents[2] / "docs/engineering-roadmap.md").read_text()
        result = PLUGIN.response(request(text))
        self.assertEqual(result["status"], "PASS")
        self.assertIn(result["candidates"][0]["id"], ("H05", "H17"))


if __name__ == "__main__":
    unittest.main()
