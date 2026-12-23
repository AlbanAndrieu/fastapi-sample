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

The scheduled pass is the owner's request to publish: when `report` prints
`NEXT_ACTION=PUBLISH_DRAFT`, run its commands (push, Draft PR). Missing SSH or
runtime evidence is `NOT_RUN` in the PR body and never stops delivery. Nobody
answers questions during a pass: apply the default of
`docs/agents/pass-decisions.md`, or add a row there, then continue.

For every continuation before the final report, make a tool call in that same
turn. Do not send a standalone promise or progress narration. Never merge.
