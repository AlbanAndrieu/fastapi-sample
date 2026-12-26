"""Contract of the thin PT-01 transport; no service, credentials, install or network."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "scripts/agent-pass-routing.sh").is_file())
TRANSPORT = ROOT / "scripts/agent-pass-routing.sh"


class CanonicalTransport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.source = self.work / "nabla-openclaw"
        self.source.mkdir()
        self.clone = self.work / "consumer"
        self.clone.mkdir()
        self.calls = self.work / "calls.json"
        self.env = {
            **os.environ,
            "PASS_ROUTING_OPENCLAW_ROOT": str(self.source),
            "CALLS": str(self.calls),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
        self.git("init", "-q")
        self.git("config", "user.name", "fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git(
            "remote",
            "add",
            "origin",
            "https://github.com/AlbanAndrieu/nabla-openclaw.git",
        )
        coder = self.source / "scripts/coder"
        coder.mkdir(parents=True)
        for name in ("devbox-pass-triage.py", "pass-routing-execute.py"):
            (coder / name).write_text(
                "import json, os, sys\nfrom pathlib import Path\n"
                "Path(os.environ['CALLS']).write_text(json.dumps(sys.argv))\n"
                "print(json.dumps({'schema':'pass-routing/v1','type':'IDLE'}))\n"
                "sys.exit(int(os.environ.get('FIXTURE_RC', 0)))\n",
            )
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.env["PASS_ROUTING_OPENCLAW_SHA"] = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.source), *args],
            env=self.env,
            text=True,
        ).strip()

    def invoke(self, mode="plan", lane="maintenance"):
        return subprocess.run(
            ["bash", str(TRANSPORT), mode, str(self.clone), lane],
            env=self.env,
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_plan_is_forwarded_without_model_or_publication(self):
        response = self.invoke()
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual(json.loads(response.stdout)["schema"], "pass-routing/v1")
        args = json.loads(self.calls.read_text())
        self.assertEqual(Path(args[0]).name, "devbox-pass-triage.py")
        self.assertEqual(
            args[1:],
            ["start", "--root", str(self.clone), "--lane", "maintenance", "--json"],
        )

    def test_execution_and_dry_run_have_single_canonical_target(self):
        for mode, tail in (("dry-run", ["--dry-run"]), ("execute", [])):
            with self.subTest(mode=mode):
                response = self.invoke(mode, "delivery")
                self.assertEqual(response.returncode, 0, response.stderr)
                args = json.loads(self.calls.read_text())
                self.assertEqual(Path(args[0]).name, "pass-routing-execute.py")
                self.assertEqual(
                    args[1:],
                    [str(self.clone), "--lane", "delivery", *tail],
                )

    def test_refusals_never_execute_or_fallback(self):
        self.env["PASS_ROUTING_OPENCLAW_SHA"] = "0" * 40
        result = self.invoke()
        self.assertEqual(result.returncode, 2)
        self.assertIn("NOT_RUN", result.stderr)
        self.assertFalse(self.calls.exists())
        self.env["PASS_ROUTING_OPENCLAW_SHA"] = self.git("rev-parse", "HEAD")
        (self.source / "scripts/coder/devbox-pass-triage.py").write_text(
            "raise SystemExit(99)\n",
        )
        self.assertEqual(self.invoke().returncode, 2)
        self.assertFalse(self.calls.exists())
        self.git("restore", "scripts/coder/devbox-pass-triage.py")
        self.git(
            "remote",
            "set-url",
            "origin",
            "https://github.com/other/nabla-openclaw.git",
        )
        self.assertEqual(self.invoke().returncode, 2)
        self.assertFalse(self.calls.exists())

    def test_native_cli_route_and_legacy_writer_refusal(self):
        cli = ROOT / "scripts/agent-pass-triage.py"
        root_arg = []
        env = {**self.env, "AGENT_PASS_ROUTING": "v1"}
        plan = subprocess.run(
            [sys.executable, str(cli), "route", *root_arg, "--lane", "delivery"],
            env=env,
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(plan.returncode, 0, plan.stderr)
        self.assertEqual(json.loads(plan.stdout)["schema"], "pass-routing/v1")
        self.calls.unlink()
        refused = subprocess.run(
            [sys.executable, str(cli), "start", *root_arg],
            env=env,
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(refused.returncode, 2)
        self.assertIn("LEGACY_WRITER_REFUSED", refused.stderr)
        self.assertFalse(self.calls.exists())

    def test_invalid_lane_and_canonical_failure(self):
        self.assertEqual(self.invoke(lane="other").returncode, 2)
        self.assertFalse(self.calls.exists())
        self.env["FIXTURE_RC"] = "17"
        self.assertEqual(self.invoke().returncode, 17)
        self.assertTrue(self.calls.exists())


if __name__ == "__main__":
    unittest.main()
