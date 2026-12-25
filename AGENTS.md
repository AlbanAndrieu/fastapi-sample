# fastapi-sample — Agent Guide

**Single source of agent policy** for Claude Code, Codex and OpenHands. `CLAUDE.md` loads `@AGENTS.md`. Load just the task-specific skill plus nearest source/tests and the *relevant roadmap row* — not the whole docs tree. Full conditional workflow: [agent playbook](docs/agent-execution-playbook.md).

## Mission, safety and ownership

- FastAPI owns API, DTO, UI, observer, costs and tests. `nabla-compose` owns TrueNAS, Freebox, secrets, DNS/Cloudflare, Gatus/Prometheus targets; Site Alban owns Next.js.
- Never mutate `master`, bypass a quality/security gate, reveal credentials, expose LAN, change irreversible state or merge without approval. Use explicit `CODED / TESTED / DEPLOYED / ACCEPTED`; `NOT_RUN`, `DENIED`, `STALE` ≠ `DOWN`.
- Priority: **H17** (catalogue V2) as first cross-repo acceptance gate; **H05** preflight was accepted on 18/12/2026 and only documented residuals remain. The [engineering roadmap](docs/engineering-roadmap.md) owns priorities, dependencies, blockers and acceptance evidence. The [OpenSpec index](openspec/README.md) maps migrated work to actionable `openspec/changes/<id>/tasks.md`; never duplicate detailed tasks in skills or runbooks.
- When a **known residual** defect is deferred, an agent **must not declare work complete** until its owner, blocker and next acceptance proof are recorded in the roadmap.

## Execution and token budget

- `AGENT_EXECUTION_MODE=workstation` only with a real checkout and expressly authorized access. Use worktree-specific `uv`, local tests and read-only bounded probes. **Une worktree Git par agent** and separate `.venv`. Never delete a `QG_LOCKED` quality lock.
- Autonomous passes: offline, no SSH/LAN/OWNER access or requests for operator action. Park missing evidence `NOT_RUN`/`DENIED` in OpenSpec; next free `[CODE]`, or measured improvement, else no change. No access retries. Authorized workstation diagnostics: [playbook](docs/agent-execution-playbook.md#ssh-access-triage). `no-GitHub-Actions/no-credit mode` never substitutes for CI or L3.
- L0: `python3 scripts/agent-task-context.py --task auto`. Only paths/branch/first check, no network. Output limited by `AGENT_CONTEXT_MAX_PATHS` (default 12). Read at most the relevant code + one matching skill + nearest test; read full runbooks only for acceptance.
- Batch independent reads and edit+L1+diff. Log only useful failures, wait via background notification, no polling or repeated unchanged roadmap. One coherent change, targeted L1 first.

### Agent pass (scheduled or delegated)

In a clean, dedicated worktree, action 1 reads this policy and action 2 **calls a tool** to execute `python3 scripts/agent-pass-triage.py start` from the **repository worktree root**. Use the script's single ITEM and exact commands; invoke `check` identically again when it reports EN_COURS. Use `start --lane maintenance` for CI debt and `start --lane delivery` for an independent OpenSpec item; a Ready PR is read-only. Reserve the final 240 s for checks/report. Its `report` owns the icon, SILENCE and PASS_RECEIPT; a CI/doc fix does not count as a functional delivery. Never infer green or silence from partial results. Until the final report, every continuation must include an actual tool call. Use explicit cwd for worktree or clone. Never merge. Unexecuted workstation gates stay NOT_RUN and never block delivery: a pass pushes its **Draft** PR on `NEXT_ACTION=PUBLISH_DRAFT`. Ask nothing; apply the reversible default of the [decision register](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/docs/owner-blockers.md). No Claude model for passes (owner's manual sessions excepted).

## Mandatory execution protocol

- CI: never use global GitHub Actions skip directives on feature/PR commits or inherited merge messages (including `[skip ci]`, `[ci skip]`, `[no ci]`, `[skip actions]`, `[actions skip]`, `skip-checks: true`). Use an explicit neutral message for reviewed base merges. Required checks run on Draft and Ready PRs; defer only optional jobs via scope/conditions. Verify exact-HEAD checks before merge; release-bot commits on the default branch are a separate exception.

1. **Reuse an existing compatible open PR**. Inspect open PR ownership and `master`/HEAD first. If closed/merged or unrelated, use a separate reviewed branch. Preserve other agents' changes.
2. **Synchronize before editing**: worktree sync and exact HEAD/base, rank changed paths and load task-specific skill. No side effects merely from discovery.
3. L1 first: `just ui-quick` or targeted pytest / `just docs-links` for docs; agent/roadmap edits require `just test-local-first` (includes native/plugin/roadmap contracts). For exhaustive local failures: `QUALITY_PYTEST_MAXFAIL=0 QUALITY_LOG_TAIL=80 bash scripts/agent-quality-gate.sh --fix`.
4. With a checkout and toolchain, run L2 (`bash scripts/agent-quality-gate.sh --fix`) and review the formatter diff. Run L3 (`bash scripts/agent-publish.sh`) after a clean commit. Record the actual result for each gate. GitHub-only checks cannot establish local L2/L3.
5. **Batch changes** and converge PR on latest base (`behind=0`, no conflicts); use `--force-with-lease` with exact expected SHA for published-branch rewrites. Inspect all **required** CI/status/review checks on final SHA, fix their root cause. Pending/skipped/stale checks are not green. Never auto-merge. Exceptions for production stability or completed cross-service migration require explicit review; never disable security scanning.
6. Runtime acceptance requires image/SHA, scope and authorized vantage. Otherwise retain the OpenSpec criterion as `NOT_RUN`; no operator request or acceptance inferred from fixtures/CI.

### Skill routing

| Work | Skill |
| --- | --- |
| Any code task (branch, tests, Draft PR) | `fastapi-sample-dev` |
| CI, PR, L2/L3 | `local-first-quality` |
| UI / runtime status | `homelab-runtime-status`, then nearby `tests/js/` |
| HTTP API/DTO | `fastapi` |
| Cloud cost/runtime | `fastapi-cloud` |
| Backstage/probes | `homelab-service-contract` |
| Python tests | `pytest-contract-testing` |
| Redis / Sentry / DB | `redis-async-lifecycle`, `sentry-workflow`, `supabase-postgres-best-practices` when needed |

Skills live in `.agents/skills/<name>/SKILL.md`, never override safety. Quick route: `just --list`, `just offline-l1`, `just ui-quick`, `just docs-links`.

## Pass-triage integration

For agent passes, use the reviewed [canonical engine](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/scripts/coder/devbox-pass-triage.py); [extension roadmap and contract](https://github.com/AlbanAndrieu/nabla-openclaw/pull/57).
Target: FastAPI as a registered extension of the common engine; never a second autonomous engine. Keep existing checks and workflows until parity at the exact SHA is proven. Do not fetch or install extension code automatically; local repo policy remains authoritative. Pilot (after reviewed core protocol 3 installation and adapter merge): from the isolated clone root, `pass-triage start --root "$(git rev-parse --show-toplevel)" --plugin fastapi-roadmap-v1`; use the identical root and plugin ID for `check` and `report`. Both engines share H05/H17 facts and preserve required CI and L1/L2/L3. Keep native scheduling until real parity; pilot/runtime `NOT_RUN`.

## OpenSpec — périmètre DECEPTION et AISEC

Pour un item migré H04/H10/HP/TP/W15/AISEC/A9 concernant ce dépôt, la roadmap
reste l'index de sélection et des preuves ; les tâches détaillées et leur
critère de sortie sont dans le changement OpenSpec lié. Lire sa proposition,
sa conception, sa spec et ses tâches avant tout code ; traiter la première
tâche `[CODE]` non cochée compatible avec la priorité et les dépendances, y compris les sous-tâches. Les recettes sans cette étiquette et les `[OWNER]` restent parquées sans bloquer la livraison. Ne pas
réimplémenter une tâche déjà reçue. Exécuter la validation OpenSpec locale
selon [le mode d'emploi](openspec/README.md), puis les gates natives ; si
le CLI ou un contrôle manque, noter NOT_RUN. Archiver uniquement après
réception revue et sans fusion automatique. Aucun skill externe ou apply
implicite. Ce périmètre n'altère pas les autres roadmaps.
