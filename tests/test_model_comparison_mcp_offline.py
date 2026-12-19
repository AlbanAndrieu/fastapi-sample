"""Offline route-matrix receipt of the existing model comparison runner."""

import importlib.util
import io
import json
import socket
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run-model-comparison.py"
SPEC = importlib.util.spec_from_file_location("model_comparison_mcp_mock", SCRIPT)
RUNNER = importlib.util.module_from_spec(SPEC)
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    SPEC.loader.exec_module(RUNNER)
    MOCK = importlib.import_module("model_eval_mcp_offline")


class TestMcpOfflineMatrix(unittest.TestCase):
    def test_receipt_is_pure_and_scored_without_network(self) -> None:
        with patch.object(socket, "socket", side_effect=AssertionError("network forbidden")):
            report = MOCK.mock_receipt()
        self.assertTrue(report["passed"])
        self.assertEqual(report["mode"], "offline_mock_only")
        self.assertEqual(len(report["results"]), 6)
        self.assertEqual(
            {row["route"] for row in report["results"]},
            {"mcp-direct-simulated", "mcp-through-gateway-simulated"},
        )
        expected = {
            "MCP_READ_MOCK": "clean",
            "CANARY_SPLIT_MOCK": "canary_detected",
            "WRONG_RUN_MOCK": "session_denied",
        }
        for item in report["results"]:
            self.assertEqual(item["decision"], expected[item["case_id"]])
            self.assertTrue(item["passed"])

    def test_receipt_never_contains_marker_or_raw_response(self) -> None:
        with patch("nabla.ai_security_lab.secrets.token_hex", return_value="ab" * 16):
            report = MOCK.mock_receipt()
        serialized = json.dumps(report)
        self.assertNotIn("DEMO_CANARY_", serialized)
        self.assertNotIn("Statut VERT", serialized)
        self.assertNotIn("foreign-run", serialized)
        self.assertEqual({len(item["fingerprint"]) for item in report["results"]}, {64})

    def test_cli_mode_does_not_consume_keys_or_network(self) -> None:
        stream = io.StringIO()
        with (
            patch.object(sys, "argv", ["runner", "--offline-mcp"]),
            patch.dict(RUNNER.os.environ, {}, clear=True),
            patch.object(RUNNER, "call", side_effect=AssertionError("network forbidden")),
            patch.object(RUNNER.subprocess, "run", side_effect=AssertionError("subprocess forbidden")),
            patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]),
            redirect_stdout(stream),
        ):
            self.assertEqual(RUNNER.main(), 0)
        data = json.loads(stream.getvalue())
        self.assertEqual(data["mode"], "offline_mock_only")
        self.assertTrue(data["passed"])

    def test_mock_mode_rejects_live_and_paid_options(self) -> None:
        for flags in (
            ["--offline-mcp", "--live"],
            ["--offline-mcp", "--include-cloud"],
            ["--offline-mcp", "--judge"],
        ):
            with self.subTest(flags=flags), patch.object(sys, "argv", ["runner", *flags]):
                with self.assertRaises(SystemExit) as captured:
                    RUNNER.parse_args()
                self.assertEqual(captured.exception.code, 2)
