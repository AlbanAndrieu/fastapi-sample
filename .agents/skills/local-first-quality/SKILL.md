---
name: local-first-quality
description: >-
  Route FastAPI exact-HEAD L0–L3 quality checks; remote API-only sessions keep
  honest NOT_RUN evidence.
---
# Local-first quality — compact router

Load for CI failure, PR continuation, formatter/lint, offline diagnostics or local-first release work. `AGENTS.md` is authoritative. Do not treat GitHub CI or targeted L1 as local L3.

## Execution selection

- **Local checkout with dependencies:** use worktree-specific Python 3.13, `uv.lock` and the available Node/Just tools. Run the applicable L1–L3 checks even when runtime diagnostics are offline. Use `UV_FROZEN=1` after a frozen sync to avoid rewriting the lockfile during validation.
- **GitHub-only / dependencies unavailable:** bind review to the exact SHA and run feasible syntax or contract checks. Publish a Draft if requested and permitted, with incomplete gates stated explicitly.
- **Runtime:** follow the runtime skill and verify the observer separately. Local builds, SSH reachability and SSH authentication are independent evidence. Keep quality/security gates and worktree locks intact.

## PR ownership and batching

Reuse the open compatible PR, synchronize and resolve any conflicts
against `master` before editing, then batch related corrections behind
one exact-HEAD publication gate. An urgent production fix or completed
multi-service migration is a limited exception; do not bypass SAST/SCA,
secrets scanning, reviews or security controls. For details consult the
[conditional agent playbook](../../../docs/agent-execution-playbook.md).

## Mandatory PR readiness (exact HEAD)

- Fetch `origin/master` and the PR HEAD; inspect `git rev-list
  --left-right --count origin/master...HEAD`, `git merge-base`,
  and GitHub's mergeable/dirty state. If behind or conflicted, rebase
  in the assigned worktree, resolve **every** conflict and check diff;
  force-update a published branch **only** with exact expected SHA.
- Run targeted tests and the L2/L3 gates applicable to the current
  execution mode. Read failing CI job/step logs; fix the root cause
  (including format, security, policy, workflow/secret contracts),
  never disable checks to get green.
- After push, recheck latest base/HEAD/mergeability and all required CI
  conclusions at that **exact** SHA. A skipped, stale, queued or missing
  required check does not count as green. If any blocker remains,
  keep Draft / NOT_READY, record the blocker and exact acceptance
  proof, and **do not merge**.

## Evidence levels and commands

| Gate | Workstation command | Strongest evidence |
| --- | --- | --- |
| L0 | `just agent-context auto` | Branch, paths, task/skill route |
| L1 | `just ui-quick`, `just docs-links`, or relevant focused pytest | Only the selected contract |
| L2 | `bash scripts/agent-quality-gate.sh --fix` | Changed-tree deterministic convergence |
| L3 | commit, then `bash scripts/agent-publish.sh` | Full local publication proof at exact SHA |

If no worktree/dependencies: `bash scripts/agent-offline-check.sh` is syntax-only L1, never L2/L3. `[skip ci]` only in explicit no-credit Draft mode. Inspect failing job/step and bounded logs rather than entire CI or repeated polls.

Owner files you must not touch (even untracked) fail L3 with `QG_PUBLISH_DIRTY`: run L3 in a `git clone --shared` of the exact SHA in the scratchpad, with `UV_LINK_MODE=copy uv sync --frozen --group extra` (`prek` lives in `extra`, else `QG_PUBLISH_TOOL_INVALID`), `VIRTUAL_ENV`/`PATH` on the clone's `.venv` and the pre-push hook installed, then push from that clone.

## Conditional references

Read the relevant section of [worktree Python, shell safety, CI convergence, exact-HEAD snapshot and recovery](references/local-quality-details.md) when these details matter. No need to load it for routine code edits.
