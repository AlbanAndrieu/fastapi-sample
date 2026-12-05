---
description: Continue one Draft PR using deterministic exact-HEAD agent pass
agent: build
---

Action 1 (tool call): from the fastapi-sample worktree root, read `AGENTS.md`
(and `CLAUDE.md` in Claude). Follow the repository's existing-PR priority.

Action 2 (tool call): from that same root, execute exactly:

```bash
python3 scripts/agent-pass-triage.py start
```

Implement the single reported `ITEM`; do not choose a neighboring roadmap task.
Execute its emitted commands with actual tools and with explicit cwd, correcting
failing code and tests. A long `check` returns either evidence or `EN_COURS`;
in the latter case repeat the identical `check` invocation. Use
`python3 scripts/agent-pass-triage.py report` for final evidence, keeping
`CODED` / `TESTED` / `DEPLOYED` / `ACCEPTED` / `NOT_RUN` distinct.

For every continuation before the final report, make a tool call in that same
turn. Do not send a standalone promise or progress narration. Never merge.
