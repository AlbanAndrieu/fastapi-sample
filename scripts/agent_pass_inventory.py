"""Inventory agent instruction candidates without reading their content."""

from __future__ import annotations

import fnmatch
from collections.abc import Callable
from pathlib import Path


def inventory(root: Path, git: Callable[..., str]) -> int:
    """List all candidate agent-loaded texts with byte sizes and possible readers."""
    paths = git("ls-files", "-z").split("\0")
    patterns = (
        "AGENTS.md",
        "CLAUDE.md",
        "agents.toml",
        ".codex/*.toml",
        ".agents/skills/*/SKILL.md",
        ".agents/skills/*/*",
        ".github/agents/*.md",
        ".github/workflows/*.yml",
        "config/prompts/*",
        "nabla/deepagents/skills/*/SKILL.md",
        ".github/ISSUE_TEMPLATE/*",
        ".github/pull_request_template.md",
        "docs/templates/*",
        "docs/*prompt*.md",
        "docs/agent-execution-playbook.md",
        "promptfooconfig.yaml",
        "job.nomad",
        "*.template",
        "*.prompt",
    )
    print("path\tbytes\tpossible_model_reader")
    for name in sorted(p for p in paths if p and any(fnmatch.fnmatch(p, g) for g in patterns)):
        f = root / name
        if f.is_symlink():
            continue
        if name == "CLAUDE.md":
            readers = "Claude"
        elif name.startswith(".codex/"):
            readers = "GPT-5.3-Codex"
        elif name.startswith(".github/") or name == "job.nomad":
            readers = "CI-or-deployer-not-agent"
        else:
            readers = "GPT-4.1,GPT-5.3-Codex,Claude-conditional"
        print(f"{name}\t{f.stat().st_size}\t{readers}")
    return 0
