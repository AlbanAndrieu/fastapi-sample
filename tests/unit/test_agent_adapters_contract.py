"""Contracts for the thin agent adapters and the shared AGENTS.md policy."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_global_agent_adapters_are_thin_and_delegate_to_agents_policy() -> None:
    adapters = (
        ROOT / "CLAUDE.md",
        ROOT / ".github" / "copilot-instructions.md",
        ROOT / ".cursor" / "rules" / "001_project-description.mdc",
    )

    for adapter in adapters:
        text = adapter.read_text(encoding="utf-8")
        assert "AGENTS.md" in text
        assert len(text.splitlines()) <= 35

    cursor_rules = ROOT / ".cursor" / "rules"
    always_on = []
    for rule in cursor_rules.glob("*.mdc"):
        text = rule.read_text(encoding="utf-8")
        if "alwaysApply: true" in text:
            always_on.append(rule.name)

    assert always_on == ["001_project-description.mdc"]


def test_obsolete_global_cursor_rules_are_removed_or_scoped() -> None:
    rules = ROOT / ".cursor" / "rules"

    for removed in (
        "001_workspace.mdc",
        "003_project-tooling.mdc",
        "100_general-style.mdc",
        "130_version-control_git.mdc",
        "301_memory.mdc",
        "302_artifacts.mdc",
    ):
        assert not (rules / removed).exists()

    katex = (rules / "111_katex-math.mdc").read_text(encoding="utf-8")
    assert "alwaysApply: false" in katex


def test_all_repository_skills_use_exact_discovery_filename() -> None:
    skills = ROOT / ".agents" / "skills"
    malformed = [path for path in skills.rglob("SKILL*") if path.is_file() and path.name != "SKILL.md"]

    assert malformed == []


def test_agents_policy_exposes_deterministic_small_model_protocol() -> None:
    policy = (ROOT / "AGENTS.md").read_text(encoding="utf-8")

    assert "## Mandatory execution protocol" in policy
    assert "### Skill routing" in policy
    assert "scripts/agent-quality-gate.sh --fix" in policy
    assert "scripts/agent-publish.sh" in policy
    assert "scripts/quality-gate.sh --publish" not in policy
    assert "no-GitHub-Actions/no-credit mode" in policy


def test_skill_inventory_has_no_empty_lock_hashes_or_obsolete_active_aliases() -> None:
    skills = ROOT / ".agents" / "skills"
    assert not (skills / "local-first-head-validation").exists()
    assert not (skills / "pfsense-api-debugging").exists()
    assert (skills / "local-first-github-head" / "SKILL.md").is_file()
    assert (ROOT / "docs/archive/2027-01-01/pfsense-api-debugging.md").is_file()
    lock = json.loads((ROOT / "skills-lock.json").read_text(encoding="utf-8"))
    assert lock["version"] == 2
    for name, entry in lock["skills"].items():
        assert (skills / name / "SKILL.md").is_file()
        assert re.fullmatch(r"[a-f0-9]{64}", entry["computedHash"]), name
