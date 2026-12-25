---
name: local-first-quality
description: >-
  Route exact-HEAD agent passes through the deterministic script; keep only
  human code review and remediation judgement in the agent.
---
# Local-first quality — compact router

Read `AGENTS.md` first. Execute `python3 scripts/agent-pass-triage.py start`
from the **fastapi-sample worktree root**, then follow the single `ITEM` and its
exact `COMMANDE` lines. Use `check --gate l1`, `l2`, `l3` as emitted. A repeated
check is safe; `EN_COURS` means run exactly the same invocation again. Read
`report` as evidence, never invent a positive status.

## PR ownership and batching

Keep related fixes in the existing compatible Draft PR; where there is none,
prepare one coherent Draft rather than a micro-PR. Follow the source and tests
for the selected failure, repair the root cause and review formatter diffs.
Never trade away security controls. Batch only related changes.

## Agent judgement

- Agent/roadmap changes: `just test-local-first` covers triage, plugin parity and the dated roadmap contract; docs-only `just docs-links` also validates that contract.
- Choose the minimal robust code correction for the imposed failure. Check
  callers and closest unit/contract tests, including adverse cases.
- When the deterministic gate fails, inspect the bounded **failed** step and
  improve the code rather than proposing a fix without implementing it.
- Keep runtime, Cloud, local tests and deployment evidence separate. L1 does
  not prove L3; GitHub-only sessions report `NOT_RUN` for unexecuted local gates.
- Report deferred work with owner, blocker and measurable acceptance evidence.

## Model-specific execution

Until the final report, every assistant continuation must actually invoke a
tool; never announce a future call as a standalone reply. This matters for
Codex because an empty continuation can terminate the turn. Use explicit
`cwd`: the worktree root for shell / `just` / `uv`, or the GitHub clone root
when only a clone exists. Do not select `NO_REPLY` from prose; only the
`SILENCE` field of `report` is authoritative.

Detailed recovery scenarios stay in
[`docs/agent-execution-playbook.md`](../../../docs/agent-execution-playbook.md).
