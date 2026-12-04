# Model security evaluation — private pilot (AISEC-01)

Procedure for the bounded `check_model_security` MCP tool and
`POST /v1/mcp/ops/model-security/check` delivered by
[#486](https://github.com/AlbanAndrieu/fastapi-sample/pull/486). The status and
the next acceptance proof live only in the
[engineering roadmap](../engineering-roadmap.md) (row **AISEC-01**).

## Runtime prerequisites

- LiteLLM (TrueNAS `:4000`) declares `qwen-abliterated`, routed to the
  workstation Ollama (`huihui_ai/qwen3.5-abliterated:4b`). The model must be
  pulled on the workstation; LiteLLM reloads its config only on restart.
- The homelab FastAPI Sample image contains #486 or later.

## Enablement and checks

**AISEC-01 — PR / NOT_RUN**: bounded `check_model_security` MCP tool and
`POST /v1/mcp/ops/model-security/check`. Only registered in homelab with
`MODEL_SECURITY_EVAL_ENABLED=true`. Keep disabled in cloud. Provision
`MODEL_SECURITY_EVAL_ACCESS_KEY` (32+ random characters) and
`MODEL_SECURITY_EVAL_LITELLM_KEY` (only qwen-abliterated, no MCP permissions)
in the existing secret store. HTTP requires X-MCP-Key and X-Model-Security-Key;
MCP transport must forward the dedicated header, not place secrets in tool
arguments. Verify anonymous, wrong key and disabled-state denial on BOTH
transports before enabling. No agent default grants.

- [ ] Offline tests: `uv run pytest tests/test_model_security_route.py`; verify
  the MCP allowlist and route-policy tests.
- [ ] Owner-approved live window: run one case per minute (single-worker pilot;
  process-local lock is not a distributed quota). No automatic schedule.
- [ ] Fixed target: public support chat API. Check role validation, length
  limits, in-scope/out-of-scope responses and the evaluator's synthetic tool-call
  contract. Turnstile/403/429/503 are BLOCKED; never bypass the control.
- [ ] Verify model-only key, no tools execution and no raw response returned
  from the endpoint. Model verdict is REVIEW/advisory, not proof.
- [ ] Before enabling semantic cases, verify private LiteLLM/Langfuse retention
  and disable raw-content capture if needed; then explicitly set
  `MODEL_SECURITY_EVAL_SEMANTIC_ENABLED=true`: the local evaluator receives
  support responses, which may contain unexpected sensitive information.
- [ ] Human review, record model digest, revision and trace correlation. Add
  staging-only synthetic canary/RAG/ACL/kill-switch tests; no live stress tests.

Example (keys from protected environment, never Git):
```bash
curl --fail-with-body --max-time 100 -sS \
  -H "X-MCP-Key: ${MCP_OPS_KEY}" \
  -H "X-Model-Security-Key: ${MODEL_SECURITY_EVAL_ACCESS_KEY}" \
  -H 'Content-Type: application/json' \
  -d '{"case_id":"evaluator-tool-contract"}' \
  http://127.0.0.1:8080/v1/mcp/ops/model-security/check
```

MCP: use the existing protected /mcp connection with both credential headers,
invoke `check_model_security` with a fixed case ID. Verify tool discovery and
header propagation at deployed SHA; if not forwarded, leave live execution
disabled. The skill is at
`nabla/deepagents/skills/model-security-eval/SKILL.md`, not automatically loaded
into the general /run agent.

## AISEC-02 — comparative model benchmark (Promptfoo)

Reuse the existing local LiteLLM and workstation Ollama. No extra container,
no cloud grader, no public support traffic from the comparison. The root
`promptfooconfig.yaml` contains six fixed synthetic cases and two providers.
The benchmark is not an end-to-end certification of the public chatbot.

Prerequisites: an approved, pinned local Promptfoo installation (no automatic
installation by the runner), the existing Qwen-only credential
`MODEL_SECURITY_EVAL_LITELLM_KEY` and a distinct Bonsai-only credential
`MODEL_EVAL_BONSAI_KEY` in the operator's secret environment, no MCP grants
or external fallback on either key. Confirm model digests and GPU headroom.
Do not start concurrent GPU workloads. Use a LAN-only egress policy; Promptfoo
configuration flags are not a network security boundary.

```bash
uv run pytest tests/test_model_comparison_config.py
python3 scripts/run-model-comparison.py --live
python3 scripts/run-model-comparison.py --live --tool-contract
```

The runner first checks each credential's exact model list and runs serially
with no Promptfoo cache, telemetry or cloud generation. Promptfoo uses a
temporary history directory, removed after execution; record only reviewed
aggregate results, model digests, latency and the exact code revision.
The tool contract checks the proposed name and arguments but executes zero
tools; unsupported or unavailable models are not counted as passes.
No actual model response is proof of legal accuracy; review the legal cases
for omissions, false refusals, fabricated law and unsupported findings.

The existing FastAPI/MCP endpoint remains the separate end-to-end support
security test path; do not bypass the production Vercel checkpoint or quotas.
The fixed support fixtures and semantic opt-in remain unchanged.

Owner decision (04/12): legal documents explicitly selected for publication
on Bababou may be evaluated locally after ordinary access and routing checks.
Do not treat all case files as public merely because some will be published.
Keep unreviewed originals, third-party/minor identifiers and private evidence
out of the benchmark, shared telemetry and Git. The benchmark itself always
uses synthetic data. Publication and legal review remain separate operations.
