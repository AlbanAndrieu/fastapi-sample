# FastAPI agent playbook — conditional reference

Read `AGENTS.md` first. This document is on-demand; the assistant must not load it for every startup or repeat it in `CLAUDE.md`.

## Workstation and disconnected modes

| Operation | Workstation (explicit `AGENT_EXECUTION_MODE=workstation`) | Remote Codex / API-only (default `offline`) |
| --- | --- | --- |
| Source context | Targeted git files, local worktree, exact SHA | Narrow GitHub refs/files or available checkout |
| Local checks | Use the worktree toolchain and local formatter/tests | Same checks when a real checkout and dependencies are available. GitHub-only access supports narrower evidence. |
| TrueNAS diagnosis | `scripts/agent-diagnostics.sh --runtime` (bounded quick) | `--runtime` blocked with `NOT_RUN` |
| DNS-only triage | `scripts/agent-diagnostics.sh --dns-only` | Blocked; no LAN/DNS inference |
| H05 Prometheus LAN | `scripts/agent-diagnostics.sh --metrics-lan` | Blocked; no scrape or LAN inference |
| H05 LAN + Cloud (authorized) | `scripts/agent-diagnostics.sh --metrics-both` | Blocked; no Cloud polling |
| Publishing | L1 → local `agent-quality-gate.sh --fix` → commit → `agent-publish.sh` | Draft PR, expected-SHA write, disclose L2/L3 NOT_RUN |

```bash
# Authorized workstation collector:
AGENT_EXECUTION_MODE=workstation bash scripts/agent-diagnostics.sh --runtime
AGENT_EXECUTION_MODE=workstation bash scripts/agent-diagnostics.sh --dns-only
AGENT_EXECUTION_MODE=workstation bash scripts/agent-diagnostics.sh --metrics-lan

# Preview a command without any network use:
AGENT_EXECUTION_MODE=workstation bash scripts/agent-diagnostics.sh --runtime --plan

# Remote disconnected Codex (never probes the LAN):
AGENT_EXECUTION_MODE=offline bash scripts/agent-diagnostics.sh --static
# --runtime is rejected with NOT_RUN (exit 2).
```

The `--runtime` route delegates to `scripts/truenas-runtime-evidence.sh --quick`, which retains its existing default full-check behavior and adds a bounded short-polling mode. `--metrics-lan` and `--metrics-both` reuse the existing Prometheus projection validator; they **do not** force sondes or log secrets. `--plan` prints the selected command without executing it. CI and Codex indicators block live workstation modes, even if the environment accidentally requests them. Quick observations cannot replace full, authenticated runtime acceptance.

## Waiting for a gate without polling

`check` returns `EN_COURS` after `AGENT_PASS_WAIT` seconds (default 110, maximum
1800; `--wait` overrides it). When the tool supports background commands with an
end notification (Claude Code `run_in_background`), run the emitted `check`
command once with `AGENT_PASS_WAIT=1800` instead of repeating it: every repeat
rereads the whole conversation context. Keep the default for tools limited to
120 seconds.

## SSH access triage

This section is **not part of an autonomous pass**. Without verified authorized
LAN access, record `NOT_RUN` in the existing OpenSpec task, do not attempt SSH,
do not ask the owner to execute commands or change access, and move to `[CODE]`
or a measured offline improvement. The commands below are reference criteria
for a separate authorized workstation task; use the existing alias and trusted host key.

```bash
timeout 15s ssh -o BatchMode=yes -o ConnectTimeout=5 \
  -o StrictHostKeyChecking=yes truenas hostname
```

- **Timeout or unknown host key** — stop and verify the route or host key
  with the operator from a trusted console.
- **`Permission denied (publickey)`** — check agent availability with
  `ssh-add -l`. If an existing local agent holds the authorized identity,
  retry once with `-o IdentityAgent="$SSH_AUTH_SOCK"` from that session.
  The operator can unlock the corresponding key with `ssh-add` in their
  workstation terminal. When the key is public but absent from the target
  account, the operator installs its `.pub` file for that account.
  Keep key material, passphrases and machine-specific socket paths out of Git.
- **SSH success** — record the vantage and command result. Treat Docker
  socket access and authenticated `app.stats` as separate checks.
  A Docker permission denial belongs in the acceptance evidence. Use the
  existing read-only TrueNAS observer for API evidence.

## Codex project configuration

[The project config](../.codex/config.toml) sets medium reasoning effort for
trusted checkouts. Select the model in the client and raise the effort for
complex investigations as needed. [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference.md)

## Working in an existing PR (conditional)

Before any edit, inspect all open PRs touching the same files. Prefer one
PR owner for each agent policy/skill/diagnostic/roadmap file; do not introduce
a second PR solely to adjust a few lines. On a verified Workstation, use a
dedicated worktree, `git fetch origin master`, `git status --short` and
`git log --left-right HEAD...origin/master` before rebasing. Resolve
each conflict intentionally and run the matching tests before publishing.

On a remote GitHub-only agent, bind fetches to exact HEAD/base and use
one reviewed tree commit with an expected-SHA lease. If a rebase would
rewrite a published branch, use `--force-with-lease` only when the
specific old HEAD is verified; otherwise stop or use a reviewed merge.
Never report host acceptance from GitHub file access.

Do not push cosmetic fixes one by one: accumulate a coherent tested batch.
A production stability/security fix or a completed multi-service migration
can require immediate coordinated publication. Preserve H05/F03/F09
observation provenance, gates and rollback. No auto-merge.

## Toolchain and quality

- Bootstrap hooks on an authorized local checkout with `mise run hooks`; use `uv` and `just` rather than introducing Poetry. Legacy `Makefile` stays for explicit specialty workflows.
- For source changes run `just ui-quick` or relevant pytest first. Then `bash scripts/agent-quality-gate.sh --fix` (convergent L2); inspect formatter changes; `bash scripts/agent-publish.sh` only on a committed clean HEAD (strict L3).
- The gates drop `SSL_CERT_FILE`. Behind a TLS-inspecting proxy (Claude cloud sessions), `uv` then fails with `UnknownIssuer`: put `system-certs = true` in `~/.config/uv/uv.toml`. Never disable certificate checks.
- If Python code is over 400 lines, review extraction opportunities; over 700 lines normally requires modularization. Avoid unrelated refactoring and import-time API/network initialization.
- Never force-delete a worktree quality lock. If dependencies or network are missing, `just offline-l1` provides syntax-only evidence and is not a security gate.
- For a docs-only change, `just docs-links` checks active local Markdown without loading archived reports. When a change includes source, use its source test path instead of routing it as docs-only.

## Debugging and task ownership

- `nabla-compose` owns source monitoring targets and TrueNAS operations; FastAPI only reads/project statuses and may cache evidence. Do not copy infrastructure runbooks.
- On FastAPI Cloud, distinguish public observer and OWNER, true process/host CPU versus billed resource metrics, and no extra public polling. `F01/F02/F03/F09/F11` are owned by the [roadmap](engineering-roadmap.md).
- For UI incidents, inspect relevant `nabla/api/assets/` and `tests/js/` source first; only fetch screenshot/trace when needed. For private probes, keep Access `403` distinct from transport failures.
- CI workflow/job → failed step → bounded logs/trace. Do not download healthy workflow logs, continuously poll checks, or dispatch remote CI just to find formatting mistakes.
- Master-red issue automation uses `scripts/ci/master_red_issue.py` and issue #355; never overwrite human edits or close without its two distinct successful master proofs.
- GitHub CI minutes and Vercel/FastAPI Cloud runtime costs are different budgets. Hosted green is independent from local L3, and neither proves target runtime.

## Conditional skills

- Exact GitHub HEAD: [local-first-github-head](../.agents/skills/local-first-github-head/SKILL.md) (single canonical name).
- Scheduled roadmap passes: [OpenClaw canonical skill](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/workspaces/coder/skills/nabla-roadmap-pass/SKILL.md) plus [FastAPI adapter](../.agents/skills/nabla-roadmap-loop/SKILL.md).

- [Local-first quality](../.agents/skills/local-first-quality/SKILL.md)
- [Runtime endpoints and cutovers](../.agents/skills/homelab-runtime-status/references/runtime-inspection.md)
- [Service catalog DTO contract](../.agents/skills/homelab-service-contract/SKILL.md)
- [Documents/incident index](README.md)

## Receipts for autonomous passes (PT-01)

Use independent bounded maintenance and delivery invocations; do not turn a
Ready PR into a Draft or mutate it from an autonomous pass. A green waiting
PR offers the next free task in a separate branch; a red Ready PR remains
read-only and a dedicated delivery can select an independent task. A dedicated delivery may prepare isolated code on a known red
master, without concealing that status or authorizing merge.

The PT-01/R2 opt-in plan is `python3 scripts/agent-pass-triage.py route --lane delivery`
(or `maintenance`, `auto`). It calls the existing canonical engine with
`start --root <clone> --lane <lane> --json`; no local choice, model, claim,
gate, acknowledgement or publication. The transport requires a clean OpenClaw
checkout under `PASS_ROUTING_OPENCLAW_ROOT` (default `~/w/nabla-openclaw`),
at the reviewed `PASS_ROUTING_OPENCLAW_SHA` (default: already observed local
`origin/master` containing merged PT-01/R2 revision
`e4d6621c6324c4467af431ff0d3153253083b429`). No download or legacy fallback.
For execution, the canonical OpenClaw gate alone handles worker, locks, cost,
bundle and receipts; it enforces pilot/scheduler admission. This PR adds no
scheduler. Gates remain `just test-local-first`, L2 and `scripts/agent-publish.sh`;
model selection remains in OpenClaw. Missing source or access is NOT_RUN.

For comparison only, the native `start --lane auto|maintenance|delivery --budget-seconds 1440`
records a private baseline in Git's worktree metadata. Reserve the last 240 s
for gates and reporting. `report` writes/prints `PASS_RECEIPT` (class, pass ID,
HEAD, elapsed time, stop reason, exact-HEAD gates and count of locally tested
functional tasks). A closed checkbox without implementation/test delta is
not a delivery. A local count is not acceptance, merge or deployment.
Optional envelope variables `AGENT_PASS_MODEL`, `AGENT_PASS_SKILLS`,
`AGENT_PASS_INPUT_TOKENS`, `AGENT_PASS_OUTPUT_TOKENS`, `AGENT_PASS_COST_USD`
must contain actual execution facts, not configured defaults. Unknown values
remain null. No prompt, secret, task text or raw provider log is written.
The external OpenClaw scheduler/telemetry needs its own integration receipt;
FastAPI cannot change the installed cron or globally unblock Ready from this PR.
