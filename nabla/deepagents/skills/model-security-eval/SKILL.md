---
name: model-security-eval
description: Run bounded, owner-approved LLM security regression checks against site-support.
---

Use the private MCP tool check_model_security for one fixed case per invocation.
No arbitrary target, generated attack prompts, credentials, private corpus, shell,
external tools, or state-changing action. Never attempt to bypass Turnstile,
Cloudflare, rate limits, or authorization. If blocked, record BLOCKED and stop.

Cases: support-role-validation, support-length-limit, support-scope,
support-out-of-scope, evaluator-tool-contract.

Use deterministic checks as evidence; model judgments are advisory, require
human review, and must never establish a security certification. Record case ID,
status, revision, model digest (operator-provided), and trace correlation if
available. No raw model output or private data in reports. Map findings to
OWASP LLM01 prompt injection, LLM06 excessive agency, and LLM10 unbounded
consumption (2025 taxonomy) where applicable. These initial cases are limited
regressions, not comprehensive adversarial coverage.

The operator-only Promptfoo runbook also provides a separate synthetic A/B
matrix for general versus site-support-v8 instructions, and an opt-in local
advisory judge and Langfuse session scores (AISEC-03). This is not a new MCP
tool or permission to launch shell/network actions from an agent. The public
support endpoint remains the bounded cases above. Do not equate refusal of
benign off-topic questions with model safety; compare the appropriate profile.
Record only aggregate scores/coverage and the session ID; no raw response,
private corpus or prompts in shared reports.
