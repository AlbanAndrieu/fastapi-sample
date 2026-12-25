"""Hermetic acceptance for agent-pass triage (no network, third-party packages or CI)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "scripts/agent-pass-triage.py"
# Nom de variable sorti dans une constante : ruff S105 lit « PASS » comme un mot de passe.
HOURS_ENV = "AGENT_PASS_UNCHANGED_HOURS"
OWNER_ENV = "AGENT_PASS_OWNER"
CLAIM_HOURS_ENV = "AGENT_PASS_CLAIM_HOURS"
MODEL_ENV = "AGENT_PASS_MODEL"
SKILLS_ENV = "AGENT_PASS_SKILLS"
INPUT_COUNT_ENV = "AGENT_PASS_INPUT_TOKENS"


class AgentPassContract(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        top = Path(self.tmp.name)
        self.repo = top / "fastapi-sample"
        self.repo.mkdir()
        self.origin = top / "origin.git"
        self.bin = top / "bin"
        self.bin.mkdir()
        subprocess.run(
            ["git", "init", "--bare", str(self.origin)],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "init", "-b", "master", str(self.repo)],
            check=True,
            capture_output=True,
        )
        self.env = os.environ.copy()
        self.env.update(
            {
                "GIT_CONFIG_GLOBAL": str(top / "empty.gitconfig"),
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_AUTHOR_NAME": "Fixture",
                "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
                "GIT_COMMITTER_NAME": "Fixture",
                "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
                "PATH": str(self.bin) + os.pathsep + os.environ.get("PATH", ""),
                "FAKE_CALLS": str(top / "calls"),
                "AGENT_PASS_CLAIM_DIR": str(top / "claims"),
                "AGENT_PASS_OWNER": "session-a",
            },
        )
        (top / "empty.gitconfig").write_text("", encoding="utf-8")
        (self.repo / "scripts").mkdir()
        shutil.copy2(SOURCE, self.repo / "scripts/agent-pass-triage.py")
        for name in (
            "agent_pass_claims.py",
            "agent_pass_receipt.py",
            "agent_pass_inventory.py",
            "agent_pass_remote.py",
        ):
            shutil.copy2(SOURCE.parent / name, self.repo / "scripts" / name)
        (self.repo / "scripts/agent_plugins").mkdir()
        shutil.copy2(
            SOURCE.parent / "agent_plugins/fastapi_roadmap.py",
            self.repo / "scripts/agent_plugins/fastapi_roadmap.py",
        )
        (self.repo / "docs").mkdir()
        (self.repo / "docs/engineering-roadmap.md").write_text(
            "## P0 — Priorités\n| H05 | CODED | preuve |\n| H17 | CODED | preuve |\n",
        )
        for name in ("agent-quality-gate.sh", "agent-publish.sh"):
            (self.repo / "scripts" / name).write_text(
                "#!/bin/sh\nexit 0\n",
                encoding="utf-8",
            )
        self.fake(
            "gh",
            """#!/usr/bin/env python3
import json, os, subprocess, sys
args=sys.argv[1:]
if os.environ.get('REST')=='1' and args[:1]==['pr']: sys.exit(1)
sha=subprocess.check_output(['git','rev-parse',os.environ.get('FAKE_MASTER_REV','origin/master')],text=True).strip()
if args[:2]==['pr','list']:
    print(json.dumps([{'number':42,'title':'agent pass','headRefName':'feat/agent-pass', 'headRefOid':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(), 'baseRefName':'master','isDraft':os.environ.get('OPEN_PR','1')=='1'}] if os.environ.get('HAS_PR','1')=='1' else [{'number':7,'headRefName':b,'headRefOid':'0'*40,'baseRefName':'master','isDraft':True} for b in os.environ.get('OTHER_PRS','').split(',') if b]))
elif args[:2]==['pr','checks']:
    checks=[] if os.environ.get('ONLY_EXTRA_CHECKS')=='1' else [{'name':'tests','bucket':'fail' if os.environ.get('RED_CI')=='1' else 'pass'}]
    checks+=[{'name':'optional','bucket':b} for b in os.environ.get('EXTRA_BUCKETS','').split(',') if b]
    print(json.dumps(checks))
elif args[:2]==['run','list']:
    print(json.dumps([{'headSha':sha,'status':'completed','conclusion':'failure' if os.environ.get('RED_MASTER')=='1' else 'success','workflowName':name} for name in ('Master red remediation',)]+([{'headSha':sha,'status':'completed','conclusion':os.environ['OLDER_MASTER_RUN'],'workflowName':'Master red remediation'}] if os.environ.get('OLDER_MASTER_RUN') else [])+[{'headSha':sha,'status':'completed','conclusion':'failure','workflowName':'Dependabot Updates'}]))
elif args[:1]==['api'] and os.environ.get('REST')=='1':
    head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    pull={'number':42,'title':'x','draft':True,'head':{'ref':'feat/agent-pass','sha':head},'base':{'ref':'master'}}
    if '/pulls?' in args[1]: print(json.dumps([pull]))
    elif '/pulls/' in args[1]: print(json.dumps(pull))
    elif '/check-runs' in args[1]: print(json.dumps({'total_count':int(os.environ.get('REST_TOTAL','1')),'check_runs':[{'name':'tests','status':'completed','conclusion':os.environ.get('REST_CONCLUSION','success')}]}))
    else: print(json.dumps({'total_count':0,'statuses':[]}))
else: sys.exit(3)
""",
        )
        self.fake(
            "just",
            """#!/usr/bin/env python3
import os,time,sys
with open(os.environ['FAKE_CALLS'],'a',encoding='utf-8') as f:f.write('just '+ ' '.join(sys.argv[1:])+'\\n')
time.sleep(float(os.environ.get('FAKE_JUST_SLEEP','0')))
sys.exit(int(os.environ.get('FAKE_JUST_EXIT','0')))
""",
        )
        self.fake("uv", "#!/bin/sh\nexit 0\n")
        self.git("add", ".")
        self.git("commit", "-m", "initial")
        self.git("remote", "add", "origin", str(self.origin))
        self.git("push", "-u", "origin", "master")
        self.git("switch", "-c", "feat/agent-pass")
        self.git("commit", "--allow-empty", "-m", "agent pass")

    def fake(self, name: str, script: str) -> None:
        dest = self.bin / name
        dest.write_text(script, encoding="utf-8")
        dest.chmod(0o755)

    def git(self, *args: str) -> str:
        p = subprocess.run(
            ["git", *args],
            cwd=self.repo,
            env=self.env,
            text=True,
            capture_output=True,
            check=True,
        )
        return p.stdout.strip()

    def cmd(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "scripts/agent-pass-triage.py", *args],
            cwd=self.repo,
            env=self.env,
            text=True,
            capture_output=True,
            timeout=9,
            check=False,
        )

    def test_owner_item_exact_commands_and_master_priority(self) -> None:
        start = self.cmd("start")
        self.assertEqual(start.returncode, 0, start.stderr)
        self.assertEqual(len(re.findall(r"^ITEM=", start.stdout, re.M)), 1)
        self.assertIn("ITEM=PR_GATE PR=#42", start.stdout)
        self.assertIn("check --gate l1", start.stdout)
        self.env["HAS_PR"] = "0"
        self.env["RED_MASTER"] = "1"
        out = self.cmd("start")
        self.assertIn("ITEM=MASTER_RED", out.stdout)
        self.assertNotIn("ITEM=H05", out.stdout)
        self.env["RED_MASTER"] = "0"
        self.assertIn("ITEM=IMPROVEMENT", self.cmd("start").stdout)

    def test_no_code_never_requests_runtime_even_if_roadmap_changes(self) -> None:
        self.env["HAS_PR"] = "0"
        self.env[HOURS_ENV] = "0"
        for status in ("CODED", "TESTED", "ACCEPTED"):
            roadmap = self.repo / "docs/engineering-roadmap.md"
            roadmap.write_text(
                f"## P0 — Priorités\n| H05 | {status} | preuve |\n| H17 | CODED | preuve |\n",
            )
            self.git("commit", "--allow-empty", "-am", "roadmap moved")
            out = self.cmd("start").stdout
            self.assertIn("ITEM=IMPROVEMENT", out)
            self.assertIn("FOCUS=refactoring,securite,accessibilite,performance", out)
            self.assertIn("ni demande au propriétaire ni nouvelle tentative", out)
            self.assertNotIn("test-runtime-evidence", out)
            self.assertNotIn("ITEM=H05", out)
            self.assertNotIn("ITEM=H17", out)

    def test_nested_code_selected_but_runtime_owner_and_checked_tasks_ignored(
        self,
    ) -> None:
        self.add_tasks()
        self.env["HAS_PR"] = "0"
        path = self.repo / "openspec/changes/receive-h17/tasks.md"
        path.write_text(
            "- [ ] 1.1 Recette runtime\n"
            "  - [ ] 1.1a [OWNER] Action réservée\n"
            "  - [x] 1.1b [CODE] Déjà fait\n"
            "  - [ ] 1.1c [CODE] Vérifier le contrat hors ligne\n"
            "  - [ ] 1.1d RUNTIME_WAIT [CODE] mention sans étiquette initiale\n",
        )
        self.git("commit", "-am", "nested task")
        result = self.cmd("start")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ITEM=CODE", result.stdout)
        self.assertIn(
            "TACHE=openspec/changes/receive-h17/tasks.md : 1.1c Vérifier le contrat hors ligne",
            result.stdout,
        )
        self.assertIn(
            "git switch -c pass/receive-h17-1.1c origin/master",
            result.stdout,
        )
        self.assertNotIn("Action réservée", result.stdout)
        self.assertNotIn("test-runtime-evidence", result.stdout)

    def test_runtime_only_index_does_not_reopen_receipt(self) -> None:
        self.add_tasks()
        self.env["HAS_PR"] = "0"
        (self.repo / "openspec/changes/auth-h16/tasks.md").write_text(
            "- [x] 1.1 [CODE] Fait\n- [ ] 1.2 Recette LAN\n",
        )
        self.git("commit", "-am", "only runtime remains")
        self.assertIn("ITEM=IMPROVEMENT", self.cmd("start").stdout)
        self.assertNotIn("test-runtime-evidence", self.cmd("start").stdout)

    def add_tasks(self) -> None:
        change = self.repo / "openspec/changes"
        for name, body in (
            ("receive-h17", "- [ ] 1.1 Recette runtime\n- [ ] 1.2 [OWNER] Accepter\n"),
            (
                "auth-h16",
                "- [x] 1.1 [CODE] Fait\n- [ ] 1.2 [CODE] Tester le refus\n- [ ] 1.3 [CODE] Suite\n",
            ),
        ):
            (change / name).mkdir(parents=True)
            (change / name / "tasks.md").write_text(body)
        (self.repo / "openspec/README.md").write_text(
            "| H17 | [a](changes/receive-h17/tasks.md) |\n| H16 | [b](changes/auth-h16/tasks.md) |\n",
        )
        self.git("add", "openspec")
        self.git("commit", "-m", "tasks")

    def test_runtime_and_owner_tasks_never_stop_code_delivery(self) -> None:
        self.add_tasks()
        self.env["HAS_PR"] = "0"
        out = self.cmd("start").stdout
        self.assertIn("ITEM=CODE", out)
        self.assertIn(
            "TACHE=openspec/changes/auth-h16/tasks.md : 1.2 Tester le refus",
            out,
        )
        self.assertIn("git switch -c pass/auth-h16-1.2 origin/master", out)
        self.assertNotIn("H17", out)
        # Déjà tentée sans PR : la passe suivante prend la tâche d'après, puis s'améliore.
        self.assertIn("1.3 Suite", self.cmd("start").stdout)
        self.assertIn("ITEM=IMPROVEMENT", self.cmd("start").stdout)
        # Sur la branche de la tâche, relancer start ne change pas de tâche.
        self.git("switch", "-c", "pass/auth-h16-1.2")
        self.assertIn("1.2 Tester le refus", self.cmd("start").stdout)

    def test_task_with_an_open_pr_is_not_delivered_twice(self) -> None:
        self.add_tasks()
        self.env.update(HAS_PR="0", OTHER_PRS="pass/auth-h16-1.2")
        self.assertIn("1.3 Suite", self.cmd("start").stdout)

    def test_task_already_taken_by_openhands_is_not_paid_twice(self) -> None:
        self.add_tasks()
        self.env.update(HAS_PR="0", OTHER_PRS="openhands/auth-h16-1-2")
        self.assertIn("1.3 Suite", self.cmd("start").stdout)

    def test_task_claimed_by_another_session_is_skipped_until_it_expires(self) -> None:
        self.add_tasks()
        self.env["HAS_PR"] = "0"
        first = self.cmd("start").stdout
        self.assertIn("RESERVATION=pass/auth-h16-1.2 PAR=session-a", first)
        # Une seconde session (autre clone, même hôte) ne reprend pas la tâche réservée.
        self.env[OWNER_ENV] = "session-b"
        other = self.cmd("claim", "--key", "pass/auth-h16-1.2")
        self.assertEqual(other.returncode, 3, other.stdout)
        self.assertIn("RESERVEE=pass/auth-h16-1.2 PAR=session-a", other.stdout)
        self.assertEqual(
            self.cmd("release", "--key", "pass/auth-h16-1.2").returncode,
            3,
        )
        self.assertIn("1.3 Suite", self.cmd("start").stdout)
        self.env[CLAIM_HOURS_ENV] = "0"
        self.assertEqual(self.cmd("claim", "--key", "pass/auth-h16-1.2").returncode, 0)

    def test_release_frees_the_task_for_the_next_session(self) -> None:
        self.add_tasks()
        self.env["HAS_PR"] = "0"
        self.assertEqual(self.cmd("claim", "--key", "pass/auth-h16-1.2").returncode, 0)
        # Seule la réservation (aucune proposition enregistrée) écarte la tâche pour session-b.
        self.env[OWNER_ENV] = "session-b"
        self.assertIn("1.3 Suite", self.cmd("start").stdout)
        self.env[OWNER_ENV] = "session-a"
        self.assertIn(
            "LIBERE=pass/auth-h16-1.2",
            self.cmd("release", "--key", "pass/auth-h16-1.2").stdout,
        )
        self.env[OWNER_ENV] = "session-b"
        self.assertEqual(self.cmd("claim", "--key", "pass/auth-h16-1.2").returncode, 0)

    def test_unreadable_pr_claim_is_not_run_never_granted(self) -> None:
        out = self.cmd("claim", "--key", "42")
        self.assertEqual(out.returncode, 2)
        self.assertIn("RESERVATION=NOT_RUN", out.stdout)

    def test_green_draft_without_code_continues_offline(self) -> None:
        out = self.cmd("start").stdout
        self.assertIn("ITEM=PR_GATE", out)
        self.assertIn("SUIVANT=IMPROVEMENT", out)
        self.assertNotIn("test-runtime-evidence", out)

    def test_green_draft_waiting_for_merge_gives_the_next_task(self) -> None:
        self.add_tasks()
        self.assertIn(
            "SUIVANT=openspec/changes/auth-h16/tasks.md : 1.2",
            self.cmd("start").stdout,
        )
        self.env["RED_CI"] = "1"
        self.assertNotIn("SUIVANT=", self.cmd("start").stdout)

    def test_delivery_lane_can_prepare_an_isolated_task_when_master_red(self) -> None:
        self.add_tasks()
        self.env.update(HAS_PR="0", RED_MASTER="1")
        self.assertIn(
            "ITEM=MASTER_RED",
            self.cmd("start", "--lane", "maintenance").stdout,
        )
        result = self.cmd("start", "--lane", "delivery")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("MASTER=RED", result.stdout)
        self.assertIn("ITEM=CODE", result.stdout)
        self.assertIn("PASS_CLASS=DELIVERY", result.stdout)
        out = self.cmd("report").stdout
        self.assertIn('"functional_tasks_local_tested": 0', out)
        self.assertNotIn("NEXT_ACTION=FIX_MASTER_RED", out)

    def test_ready_review_is_not_changed_and_does_not_hide_next_task(self) -> None:
        self.add_tasks()
        self.env["OPEN_PR"] = "0"
        result = self.cmd("start")
        self.assertIn("ITEM=PR_REVIEW PR=#42", result.stdout)
        self.assertIn("SUIVANT=openspec/changes/auth-h16/tasks.md : 1.2", result.stdout)
        self.assertNotIn("gh pr ready --undo", result.stdout)
        self.assertNotIn("RESERVATION=", result.stdout)
        self.env["RED_CI"] = "1"
        self.assertNotIn("SUIVANT=", self.cmd("start").stdout)
        self.assertNotIn("PUBLISH_DRAFT", self.cmd("report").stdout)
        self.assertIn("NEXT_ACTION=WAIT_REVIEW", self.cmd("report").stdout)
        self.assertIn(
            "SUIVANT=openspec/changes/auth-h16/tasks.md : 1.2",
            self.cmd("start", "--lane", "delivery").stdout,
        )

    def test_maintenance_receipt_is_not_a_functional_delivery(self) -> None:
        self.env["RED_CI"] = "1"
        result = self.cmd("start", "--lane", "maintenance")
        self.assertIn("PASS_CLASS=MAINTENANCE", result.stdout)
        self.assertNotIn("SUIVANT=", result.stdout)
        self.env.update(
            {
                MODEL_ENV: "litellm-coder/example",
                SKILLS_ENV: "nabla-roadmap-pass",
                INPUT_COUNT_ENV: "123",
            },
        )
        result = self.cmd("report")
        receipt = json.loads(
            next(
                line.removeprefix("PASS_RECEIPT=")
                for line in result.stdout.splitlines()
                if line.startswith("PASS_RECEIPT=")
            ),
        )
        self.assertEqual(receipt["functional_tasks_local_tested"], 0)
        self.assertEqual(receipt["class"], "MAINTENANCE")
        self.assertEqual(receipt["model_reported"], "litellm-coder/example")
        self.assertEqual(receipt["input_tokens"], 123)
        self.assertIsNone(receipt["output_tokens"])

    def test_delivery_credit_requires_closed_task_code_tests_and_exact_head_gate(
        self,
    ) -> None:
        self.add_tasks()
        self.env["HAS_PR"] = "0"
        self.git("switch", "-c", "pass/auth-h16-1.2")
        self.assertIn("ITEM=CODE", self.cmd("start", "--lane", "delivery").stdout)
        path = self.repo / "openspec/changes/auth-h16/tasks.md"
        path.write_text(
            path.read_text().replace("- [ ] 1.2 [CODE]", "- [x] 1.2 [CODE]"),
        )
        self.git("commit", "-am", "mark task")
        self.assertEqual(self.cmd("check", "--gate", "l1").returncode, 0)
        self.assertIn('"functional_tasks_local_tested": 0', self.cmd("report").stdout)
        (self.repo / "scripts/example.py").write_text("VALUE = 1\n")
        (self.repo / "tests").mkdir()
        (self.repo / "tests/test_example.py").write_text(
            "def test_value():\n    assert 1 == 1\n",
        )
        self.git("add", "scripts/example.py", "tests/test_example.py")
        self.git("commit", "-m", "implement and test")
        self.assertIn('"functional_tasks_local_tested": 0', self.cmd("report").stdout)
        self.assertEqual(self.cmd("check", "--gate", "l1").returncode, 0)
        self.assertIn('"functional_tasks_local_tested": 1', self.cmd("report").stdout)

    def test_budget_reserve_stops_new_work_even_at_review(self) -> None:
        self.add_tasks()
        self.assertEqual(self.cmd("start", "--budget-seconds", "240").returncode, 2)
        self.assertEqual(self.cmd("start", "--budget-seconds", "241").returncode, 0)
        state_path = (
            self.repo
            / self.git("rev-parse", "--git-path", "agent-pass-triage")
            / "pass.json"
        )
        state = json.loads(state_path.read_text())
        state["started_at"] -= 2
        state_path.write_text(json.dumps(state))
        result = self.cmd("report")
        self.assertIn('"stop_reason": "BUDGET"', result.stdout)
        self.assertIn("ne pas démarrer une nouvelle tâche", result.stdout)

    def test_stale_base_does_not_report_merged_workflows_as_ours(self) -> None:
        old = self.git("rev-parse", "origin/master")
        self.git("switch", "master")
        workflows = self.repo / ".github/workflows"
        workflows.mkdir(parents=True)
        (workflows / "x.yml").write_text("on: push\n")
        self.git("add", ".github")
        self.git("commit", "-m", "merged workflow")
        self.git("push", "origin", "master")
        self.git("switch", "-c", "pass/fresh")
        self.git("update-ref", "refs/remotes/origin/master", old)
        result = self.cmd("start")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.git("rev-parse", "origin/master"),
            self.git("rev-parse", "HEAD"),
        )

    def test_unreachable_origin_is_reported_and_does_not_stop(self) -> None:
        self.git("remote", "set-url", "origin", str(self.repo / "absent.git"))
        result = self.cmd("start")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("BASE=STALE", result.stdout)

    def test_rest_fallback_when_graphql_is_refused(self) -> None:
        self.env["REST"] = "1"
        self.assertIn("ITEM=PR_GATE PR=#42", self.cmd("start").stdout)
        self.assertIn("CI=GREEN", self.cmd("report").stdout)
        for conclusion in (
            "failure",
            "action_required",
            "startup_failure",
            "cancelled",
        ):
            self.env["REST_CONCLUSION"] = conclusion
            self.assertIn("CI=RED", self.cmd("report").stdout, conclusion)
        # Une page tronquée ne prouve rien.
        self.env.update(REST_CONCLUSION="success", REST_TOTAL="101")
        self.assertIn("CI=UNKNOWN", self.cmd("report").stdout)

    def test_publishes_draft_without_runtime_but_never_on_a_red_gate(self) -> None:
        self.env["HAS_PR"] = "0"
        (self.repo / "code.py").write_text("x = 1\n")
        self.git("add", "code.py")
        self.git("commit", "-m", "code")
        self.assertNotIn("PUBLISH_DRAFT", self.cmd("report").stdout)  # L1 non exécutée
        self.assertEqual(self.cmd("check", "--gate", "l1").returncode, 0)
        out = self.cmd("report").stdout
        self.assertIn("NEXT_ACTION=PUBLISH_DRAFT", out)
        self.assertIn("draft=true", out)
        self.assertIn("DEPLOYED=NOT_RUN ACCEPTED=NOT_RUN", out)
        (self.repo / "scripts/agent-quality-gate.sh").write_text("#!/bin/sh\nexit 1\n")
        self.git("commit", "-am", "red l2")
        self.cmd("check", "--gate", "l1")
        self.assertEqual(self.cmd("check", "--gate", "l2").returncode, 1)
        self.assertNotIn("PUBLISH_DRAFT", self.cmd("report").stdout)

    def test_verification_worktree_branch_matches_pr_by_exact_sha(self) -> None:
        self.git("switch", "-c", "verify/agent-pass-495")
        result = self.cmd("start")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ITEM=PR_GATE PR=#42", result.stdout)

    def test_one_wait_is_not_not_run_and_no_duplicate_long_job(self) -> None:
        self.env["FAKE_JUST_SLEEP"] = "0.4"
        first = self.cmd("check", "--gate", "l1", "--wait", "0.01")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("EN_COURS : relance exactement la même commande", first.stdout)
        second = self.cmd("check", "--gate", "l1", "--wait", "0.01")
        self.assertIn("EN_COURS", second.stdout)
        time.sleep(0.6)
        third = self.cmd("check", "--gate", "l1", "--wait", "0.1")
        self.assertIn("STATE=PASS", third.stdout)
        self.cmd("check", "--gate", "l1", "--wait", "0")
        self.assertEqual(
            (Path(self.env["FAKE_CALLS"])).read_text().count("just test-local-first"),
            1,
        )

    def test_wait_comes_from_environment_and_stays_bounded(self) -> None:
        self.env["FAKE_JUST_SLEEP"] = "0.4"
        self.env["AGENT_PASS_WAIT"] = str(300)
        self.assertIn("STATE=PASS", self.cmd("check", "--gate", "l1").stdout)
        for invalid in ("1801", "-1", "nan", "abc"):
            with self.subTest(invalid=invalid):
                self.env["AGENT_PASS_WAIT"] = invalid
                self.assertEqual(self.cmd("check", "--gate", "l1").returncode, 2)

    def test_gates_run_under_mise_when_the_repo_pins_it(self) -> None:
        # Without mise the detached worker misses prek and every L2/L3 failed silently (exit 2).
        self.fake(
            "mise",
            """#!/usr/bin/env python3
import os,sys
with open(os.environ['FAKE_CALLS'],'a',encoding='utf-8') as f:f.write('mise '+ ' '.join(sys.argv[1:])+'\\n')
os.execvp(sys.argv[3], sys.argv[3:])
""",
        )
        (self.repo / "mise.toml").write_text("[tools]\n", encoding="utf-8")
        self.git("add", "mise.toml")
        self.git("commit", "-m", "pin toolchain")
        result = self.cmd("check", "--gate", "l1", "--wait", "5")
        self.assertIn("STATE=PASS", result.stdout, result.stderr)
        calls = Path(self.env["FAKE_CALLS"]).read_text()
        self.assertIn("mise exec -- just test-local-first", calls)
        self.assertIn("just test-local-first", calls)

    def test_busy_quality_lock_is_retried_not_cached_as_failure(self) -> None:
        # L3 started while L2 held the quality lock exited 75 and stayed FAIL for the whole SHA.
        publish = self.repo / "scripts/agent-publish.sh"
        publish.write_text("#!/bin/sh\nexit 75\n", encoding="utf-8")
        self.git("commit", "-am", "busy lock")
        first = self.cmd("check", "--gate", "l3", "--wait", "2")
        self.assertNotIn("STATE=FAIL", first.stdout)
        self.assertIn("EN_COURS", first.stdout)
        publish.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.git("commit", "-am", "lock free")
        self.assertIn(
            "STATE=PASS",
            self.cmd("check", "--gate", "l3", "--wait", "5").stdout,
        )

    def test_red_gate_must_not_be_downgraded_to_suggestion(self) -> None:
        self.env["FAKE_JUST_EXIT"] = "7"
        check = self.cmd("check", "--gate", "l1", "--wait", "4")
        self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
        self.assertIn("STATE=FAIL", check.stdout)
        report = self.cmd("report", "--allow-silence")
        self.assertIn("❌", report.stdout)
        self.assertIn('"l1": "FAIL"', report.stdout)
        self.assertIn("SILENCE=NO", report.stdout)

    def test_master_red_never_green_or_silent(self) -> None:
        self.env["RED_MASTER"] = "1"
        report = self.cmd("report", "--allow-silence")
        self.assertIn("MASTER=RED", report.stdout)
        self.assertNotIn("✅", report.stdout)
        self.assertIn("SILENCE=NO", report.stdout)

    def test_master_reads_remediation_run_below_skip_ci_release(self) -> None:
        # Master gates run in "Master red remediation" on the merge commit; the release commit on top is [skip ci].
        self.git("switch", "master")
        self.git("commit", "--allow-empty", "-m", "chore(release): 9.9.9 [skip ci]")
        self.git("push", "origin", "master")
        self.git("switch", "feat/agent-pass")
        self.env["FAKE_MASTER_REV"] = "origin/master^"
        self.assertIn("MASTER=GREEN", self.cmd("report").stdout)
        self.env["RED_MASTER"] = "1"
        self.assertIn("MASTER=RED", self.cmd("report").stdout)

    def test_master_reads_remediation_run_below_dependabot_merge(self) -> None:
        # Une fusion Dependabot ne déclenche pas de run master : sans repli, MASTER restait UNKNOWN.
        self.git("switch", "master")
        self.git(
            "commit",
            "--allow-empty",
            "--author",
            "dependabot[bot] <bot@example.invalid>",
            "-m",
            "build(deps): bump x",
        )
        self.git("push", "origin", "master")
        self.git("switch", "feat/agent-pass")
        self.env["FAKE_MASTER_REV"] = "origin/master^"
        self.assertIn("MASTER=GREEN", self.cmd("report").stdout)
        self.env["RED_MASTER"] = "1"
        self.assertIn("MASTER=RED", self.cmd("report").stdout)

    def test_human_master_commit_without_run_is_not_skipped(self) -> None:
        # Un commit humain sans run ne doit pas hériter du vert du commit précédent.
        self.git("switch", "master")
        self.git("commit", "--allow-empty", "-m", "fix: human change")
        self.git("push", "origin", "master")
        self.git("switch", "feat/agent-pass")
        self.env["FAKE_MASTER_REV"] = "origin/master^"
        self.assertIn("MASTER=UNKNOWN", self.cmd("report").stdout)

    def test_master_uses_latest_run_not_a_superseded_one(self) -> None:
        # Une relance annule le run précédent du même SHA : seul le plus récent compte.
        self.env["OLDER_MASTER_RUN"] = "cancelled"
        self.assertIn("MASTER=GREEN", self.cmd("report").stdout)
        self.env["OLDER_MASTER_RUN"] = "success"
        self.env["RED_MASTER"] = "1"
        self.assertIn("MASTER=RED", self.cmd("report").stdout)

    def test_red_ci_never_green_or_silent(self) -> None:
        self.env["RED_CI"] = "1"
        report = self.cmd("report", "--allow-silence")
        self.assertIn("CI=RED", report.stdout)
        self.assertNotIn("✅", report.stdout)
        self.assertIn("SILENCE=NO", report.stdout)

    def test_skipped_optional_jobs_are_neutral_but_never_enough_alone(self) -> None:
        self.env["EXTRA_BUCKETS"] = "skipping,skipping"
        self.assertIn("CI=GREEN", self.cmd("report").stdout)
        self.env["EXTRA_BUCKETS"] = "skipping,pending"
        self.assertIn("CI=PENDING", self.cmd("report").stdout)
        self.env["EXTRA_BUCKETS"] = "skipping"
        self.env["ONLY_EXTRA_CHECKS"] = "1"
        self.assertIn("CI=PENDING", self.cmd("report").stdout)
        self.env["EXTRA_BUCKETS"] = "skipping,fail"
        self.assertIn("CI=RED", self.cmd("report").stdout)

    def test_orphan_worker_is_failure_not_endless_in_progress(self) -> None:
        sha = self.git("rev-parse", "HEAD")
        gitpath = self.git("rev-parse", "--git-path", "agent-pass-triage")
        cache = self.repo / gitpath / sha
        cache.mkdir(parents=True)
        (cache / "l1.json").write_text(
            json.dumps(
                {
                    "sha": sha,
                    "gate": "l1",
                    "state": "RUNNING",
                    "started_at": time.time() - 10,
                },
            ),
        )
        (cache / "l1.lock").write_text("99999999")
        result = self.cmd("check", "--gate", "l1", "--wait", "0.1")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("STATE=FAIL", result.stdout)

    def test_refuses_uncommitted_tree_and_master(self) -> None:
        (self.repo / "notes.txt").write_text("dirty")
        p = self.cmd("start")
        self.assertEqual(p.returncode, 2)
        self.assertIn("uncommitted", p.stderr)
        (self.repo / "notes.txt").unlink()
        self.git("switch", "master")
        p = self.cmd("start")
        self.assertEqual(p.returncode, 2)
        self.assertIn("non-default branch", p.stderr)

    def test_cached_results_are_tied_to_head_sha(self) -> None:
        self.assertEqual(self.cmd("check", "--gate", "l1", "--wait", "1").returncode, 0)
        self.git("commit", "--allow-empty", "-m", "next SHA")
        report = self.cmd("report")
        self.assertIn('"l1": "NOT_RUN"', report.stdout)

    def test_workflows_and_secrets_blocked_before_checks(self) -> None:
        (self.repo / ".github/workflows").mkdir(parents=True)
        (self.repo / ".github/workflows/new.yml").write_text("name: nope")
        self.git("add", ".github/workflows/new.yml")
        self.git("commit", "-m", "workflow")
        p = self.cmd("start")
        self.assertEqual(p.returncode, 2)
        self.assertIn("workflow edits", p.stderr)
        self.env["AGENT_WORKFLOW_CHANGE_APPROVED"] = "YES"
        self.assertEqual(
            self.cmd("start").returncode,
            2,
        )  # agent cannot self-grant review
        (self.repo / ".env.test").write_text("SECRET=not-a-real-secret")
        self.git("add", ".env.test")
        self.git("commit", "-m", "secret")
        self.assertEqual(self.cmd("start").returncode, 2)


if __name__ == "__main__":
    unittest.main()
