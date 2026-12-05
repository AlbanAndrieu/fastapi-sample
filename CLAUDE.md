# Claude Code instructions

@AGENTS.md

Use `AGENT_EXECUTION_MODE=workstation` only when executing in the real
connected workstation environment. Otherwise keep the default `offline`.
Load skills by task; avoid reading all skills and references on startup.

For scheduled agent passes, tool action 2 invokes `python3 scripts/agent-pass-triage.py start` from the worktree root. Tool calls continue until the final report; never substitute a standalone announcement. The script determines the report status and silence eligibility.
