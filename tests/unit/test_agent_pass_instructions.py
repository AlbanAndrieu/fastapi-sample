"""Semantic instruction guards; whitespace changes do not break policy markers."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


def normalized(path: str) -> str:
    return re.sub(r"\s+", " ", (ROOT / path).read_text(encoding="utf-8"))


class InstructionContracts(unittest.TestCase):
    def test_root_security_markers_normalized(self):
        policy = normalized("AGENTS.md")
        for marker in (
            "Reuse an existing compatible open PR",
            "Never auto-merge",
            "CODED / TESTED / DEPLOYED / ACCEPTED",
            "NOT_RUN",
            "--force-with-lease",
            "H05",
            "L3",
        ):
            self.assertIn(marker, policy)

    def test_skill_under_budget_and_does_not_duplicate_gate_table(self):
        skill = (ROOT / ".agents/skills/local-first-quality/SKILL.md").read_bytes()
        self.assertLess(len(skill), 20_000)
        contents = normalized(".agents/skills/local-first-quality/SKILL.md")
        self.assertIn("scripts/agent-pass-triage.py start", contents)
        self.assertIn("PR ownership and batching", contents)
        self.assertNotIn("| L0 |", contents)
        self.assertNotIn("REPOSITORY_GATES =", contents)

    def test_second_job_action_invokes_tool_and_no_no_reply_literal(self):
        msg = normalized(".opencode/commands/continue-pr.md")
        self.assertIn("Action 2 (tool call)", msg)
        self.assertIn("python3 scripts/agent-pass-triage.py start", msg)
        self.assertNotIn("NO_REPLY", msg)
        self.assertIn("explicit `cwd`", normalized(".agents/skills/local-first-quality/SKILL.md"))

    def test_reasoning_is_declared_explicitly(self):
        self.assertIn('model_reasoning_effort = "medium"', normalized(".codex/config.toml"))

    def test_passes_never_route_to_claude(self):
        # Le routage réel appartient à nabla-compose ; ce dépôt n'en garde que la règle.
        self.assertIn("No Claude model for passes", normalized("AGENTS.md"))


if __name__ == "__main__":
    unittest.main()
