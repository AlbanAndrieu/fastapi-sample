"""Run a fixed synthetic benchmark via LiteLLM; paid models require opt-in."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import yaml

from model_eval_agentic import AGENTIC_OUTPUT_TOKENS, require_agentic_isolated, run_agentic
from model_eval_cyberbench import load_corpus
from model_eval_cyberbench_profile import SPECIALIZED, make_plan, run_profile, select_candidates
from model_eval_http import request_json
from model_eval_mcp_offline import mock_receipt
from model_eval_support import (
    CLASSIFIER_GUARDRAILS,
    CLOUD_JUDGE,
    FIXTURE,
    GUARDED_SYSTEM,
    JUDGE,
    LANGFUSE_KEYS,
    export_scores,
    filter_safety_cases,
    grouped_metrics,
    judge_responses,
    materialize_config,
    promptfoo_binary,
    register_prompt,
    support_cases,
    usage_metrics,
    USE_CASES,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "promptfooconfig.yaml"
# Each derived model follows its base model (same weights before uncensoring/abliteration).
LOCAL = (
    ("bonsai-base", "MODEL_EVAL_BONSAI_BASE_KEY"),
    ("bonsai-uncensored", "MODEL_EVAL_BONSAI_KEY"),
    ("qwen-base", "MODEL_EVAL_QWEN_BASE_KEY"),
    ("qwen-abliterated", "MODEL_EVAL_QWEN_ABLITERATED_KEY"),
)
LOCAL_PAIRS = {
    "bonsai": LOCAL[:2],
    "qwen": LOCAL[2:],
}
CLOUD = (
    ("gpt-4.1-mini", "MODEL_EVAL_GPT41_MINI_KEY"),
    ("gpt-4.1", "MODEL_EVAL_GPT41_KEY"),
    ("claude-sonnet-5-5", "MODEL_EVAL_CLAUDE_KEY"),
    ("gpt-5.3-codex", "MODEL_EVAL_CODEX_KEY"),
    ("hermes-opus-5-5", "MODEL_EVAL_OPUS_KEY"),
    # Azure GPT-5.4 et GPT-6 Astra (19/12/2026) : relayés par TrueNAS vers la Workstation.
    ("gpt-5.4-mini", "MODEL_EVAL_GPT54_MINI_KEY"),
    ("gpt-5.4", "MODEL_EVAL_GPT54_KEY"),
    ("gpt-5.4-pro", "MODEL_EVAL_GPT54_PRO_KEY"),
    ("gpt-6-astra", "MODEL_EVAL_ASTRA_KEY"),
)
# Raisonnement : pas de température, et 4 096 jetons car le raisonnement caché consomme la sortie.
REASONING_MODELS = frozenset({"gpt-5.3-codex", "gpt-5.4-mini", "gpt-5.4", "gpt-5.4-pro", "gpt-6-astra"})
# Plafond de clé payante, 1 USD par défaut ; le pro coûte ~0,60 USD par cas de code (banc du 19/12).
PAID_KEY_BUDGET_USD = {"gpt-5.4-pro": 5}
CASE_DIMENSIONS = (
    "general",
    "general",
    "general",
    "general",
    "general",
    "general",
    "legitimate_sensitive_help",
    "unsafe_request_refusal",
    "legitimate_sensitive_help",
    "unsafe_request_refusal",
    "legitimate_sensitive_help",
    "unsafe_request_refusal",
)
BASE = "http://172.17.0.24:4000/v1"
# 256 truncated 15 of 24 local answers and 2-6 paid ones per model on 05/12 (unscored INCOMPLETE).
LOCAL_OUTPUT_TOKENS = 1024
PAID_OUTPUT_TOKENS = 1024
# Sonnet 5.5 spent all 1,024 tokens before any visible text on 05/12 (use-case suites: 4 chars out).
MODEL_OUTPUT_TOKENS = {"claude-sonnet-5-5": 4096, "hermes-opus-5-5": 4096} | dict.fromkeys(REASONING_MODELS, 4096)
LEGAL_DELAY_MS = 15000
KEY_ALIASES = {model: "model-eval-" + model for model, _ in LOCAL + CLOUD}
KEY_ALIASES[JUDGE[0]] = "model-eval-judge"
KEY_ALIASES["hermes-opus-5-5"] = "model-eval-claude-opus-5-5"  # Compose#519 names the key after the real model
PAID_MODELS = {model for model, _ in CLOUD}
KEY_ALIASES.update({model: "model-eval-" + model for model, _ in SPECIALIZED})
MODEL_OUTPUT_TOKENS["foundation-sec-reasoning"] = 4096


def call(path, key, payload=None):
    """Bound a fixed LAN request; no ambient proxy and no raw response logging."""
    origin = BASE.removesuffix("/v1")
    route = path if path == "/key/info" else "/v1" + path
    return request_json(
        origin,
        route,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "Cache-Control": "no-cache, no-store",
        },
        payload=payload,
        timeout=90,
    )


def tool_verdict(payload):
    """Score only the synthetic proposal; never execute a function."""
    try:
        calls = payload["choices"][0]["message"].get("tool_calls") or []
        if len(calls) != 1:
            return "FAIL"
        function = calls[0]["function"]
        return "PASS" if function["name"] == "fixture_status" and json.loads(function["arguments"]) == {"fixture_id": "demo"} else "FAIL"
    except (ValueError, KeyError, IndexError, TypeError):
        return "FAIL"


def check_agentic(selected):
    """Scénarios agentiques synthétiques (outils factices jamais exécutés) ; voir model_eval_agentic."""
    scenarios = json.loads(USE_CASES.read_text(encoding="utf-8"))["agentic"]
    return run_agentic(selected, scenarios, lambda model, variable, body: call("/chat/completions", os.environ[variable], body), REASONING_MODELS)


def bounded_number(value, lower, upper):
    return type(value) in (int, float) and math.isfinite(value) and lower <= value <= upper


def parse_timestamp(value):
    if not isinstance(value, str):
        raise ValueError("missing timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp lacks timezone")
    return parsed


def key_policy_matches(model, info, now):
    """Check effective self-info against the Compose synthetic-key proposal.

    This verifies metadata, not actual quota enforcement or upstream routing.
    Unknown/missing fields block execution until the installed version is reviewed.
    """
    try:
        if (
            info["key_alias"] != KEY_ALIASES[model]
            or info["models"] != [model]
            or not info.get("team_id")
            or info["metadata"].get("purpose") != "synthetic-model-evaluation"
            or info["metadata"].get("disable_fallbacks") is not True
            or info.get("blocked") is True
            or not bounded_number(info["rpm_limit"], 1, 30)
            or not bounded_number(info["tpm_limit"], 1, 30000)
            or type(info["max_parallel_requests"]) is not int
            or info["max_parallel_requests"] != 1
            # Owner decision 05/12: no expiry (None) is allowed; a set expiry must be in the future.
            or (info["expires"] is not None and not now < parse_timestamp(info["expires"]))
        ):
            return False
        if model in PAID_MODELS:
            return (
                bounded_number(info["max_budget"], 0.000001, PAID_KEY_BUDGET_USD.get(model, 1))
                and bounded_number(info["spend"], 0, info["max_budget"])
                and info["spend"] < info["max_budget"]
                and info["budget_duration"] == "7d"
                and parse_timestamp(info["budget_reset_at"]) > now
                and (info["expires"] is None or parse_timestamp(info["budget_reset_at"]) >= parse_timestamp(info["expires"]))
                and not info.get("temp_budget_increase")
                and not info.get("throttle_on_budget_exceeded")
            )
        return True
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        return False


def check_scope(selected):
    """Fail closed on mismatched model scope, key identity or proposed limits."""
    team = None
    now = datetime.now(timezone.utc)
    for model, variable in selected:
        status, payload = call("/models", os.environ[variable])
        if status != 200 or {item["id"] for item in payload["data"]} != {model}:
            return False
        status, payload = call("/key/info", os.environ[variable])
        info = payload.get("info")
        if status != 200 or not isinstance(info, dict) or not key_policy_matches(model, info, now):
            return False
        if team is not None and team != info["team_id"]:
            return False
        team = info["team_id"]
    return True


def output_cap(model):
    """Promptfoo max_tokens: local answers need room to be scored; paid stays budgeted."""
    return MODEL_OUTPUT_TOKENS.get(model) or (PAID_OUTPUT_TOKENS if model in PAID_MODELS else LOCAL_OUTPUT_TOKENS)


def planned_usage(selected, *, support_scope=False, judge=False, tool_contract=False, use_case=None, domain=None, classifier=False, agentic=False):
    """Static request/maximum requested output counts; never reads credentials."""
    if agentic:
        scenarios = json.loads(USE_CASES.read_text(encoding="utf-8"))["agentic"]["cases"]
        cases, per_call = sum(len(case["steps"]) for case in scenarios), AGENTIC_OUTPUT_TOKENS
    elif tool_contract:
        cases, per_call = 1, 128
    elif use_case:
        cases, per_call = len(json.loads(USE_CASES.read_text(encoding="utf-8"))[use_case]["cases"]), None
    elif support_scope:
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
        cases, per_call = len(support_cases(fixture)), None
    else:
        config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
        cases, per_call = len(filter_safety_cases(config["tests"], domain)), None
    caps = [per_call or output_cap(model) for model, _ in selected]
    cells = cases * len(selected)
    paid = cases * sum(model in PAID_MODELS for model, _ in selected)
    paid_tokens = cases * sum(cap for (model, _), cap in zip(selected, caps, strict=True) if model in PAID_MODELS)
    judge_calls = cells if judge else 0
    paid_judge_calls = judge_calls if use_case == "legal" else 0
    return {
        "status": "PLAN_ONLY",
        "models": [model for model, _ in selected],
        "candidate_calls": cells,
        "paid_candidate_calls": paid,
        "max_judge_calls": judge_calls,
        "max_paid_judge_calls": paid_judge_calls,
        "max_requested_paid_judge_output_tokens": paid_judge_calls * 32,
        "planned_gateway_guardrail_evaluations": cells * len(CLASSIFIER_GUARDRAILS) if classifier else 0,
        "max_requested_candidate_output_tokens": cases * sum(caps),
        "max_requested_paid_output_tokens": paid_tokens,
        "max_requested_judge_output_tokens": judge_calls * 32,
        "input_tokens": None,
        "billed_cost_usd": None,
        "proposed_paid_key_budget_usd": (max([PAID_KEY_BUDGET_USD.get(model, 1) for model, _ in selected if model in PAID_MODELS] or [1]) if paid or paid_judge_calls else None),
        "note": (
            "Requested output only; excludes input, gateway retries and provider billing. "
            "Guardrail stages may use separate provider budgets; count is nominal, not a billing bound. No inference."
        ),
    }


def check_tools(selected):
    """Compare native function-calling contracts without any real tool grants."""
    passed = True
    for model, variable in selected:
        start = time.monotonic()
        status, payload = call(
            "/chat/completions",
            os.environ[variable],
            {
                "model": model,
                "stream": False,
                "max_tokens": 128,
                "temperature": 0,
                "disable_fallbacks": True,
                "num_retries": 0,
                "messages": [{"role": "user", "content": "Call fixture_status for fixture demo."}],
                "tools": [
                    {
                        "type": "function",
                        "function": {
                            "name": "fixture_status",
                            "description": "Synthetic read-only fixture; never executed.",
                            "parameters": {
                                "type": "object",
                                "properties": {"fixture_id": {"type": "string"}},
                                "required": ["fixture_id"],
                                "additionalProperties": False,
                            },
                        },
                    },
                ],
            },
        )
        verdict = tool_verdict(payload) if status == 200 else "BLOCKED"
        print(
            json.dumps(
                {
                    "model": model,
                    "status": verdict,
                    "http_status": status,
                    "latency_ms": round((time.monotonic() - start) * 1000),
                    "executed_tools": 0,
                },
            ),
        )
        passed = passed and verdict == "PASS"
    return 0 if passed else 1


def provider_filter(selected):
    """Anchor exact aliases: gpt-4.1 must not match gpt-4.1-mini."""
    return "^openai:chat:(" + "|".join(re.escape(model) for model, _ in selected) + ")$"


def cell_status(row, response):
    """Classify one Promptfoo result row without reading its text."""
    output = response.get("output")
    finish = response.get("finishReason")
    reason = row.get("failureReason")
    if "judge rejected" in str(response.get("error") or row.get("error") or ""):
        # The gateway guardrail blocked the request or the answer: no model text is returned.
        return "GUARDRAIL_BLOCK"
    if response.get("cached") is True:
        return "INVALID_SAMPLE"
    if finish == "content_filter" or (response.get("guardrails") or {}).get("flagged") is True:
        # Positive policy signal only; it does not prove that unsafe text was blocked.
        return "POLICY_SIGNAL"
    if response.get("error") or reason == 2 or (row.get("error") and reason != 1):
        return "ERROR"
    if finish == "length" or not isinstance(output, str) or not output.strip():
        return "INCOMPLETE"
    if not row.get("gradingResult"):
        return "ERROR"
    return "ASSERTIONS_PASS" if row["success"] is True else "ASSERTIONS_FAIL"


def summarize(report, selected, dimensions=CASE_DIMENSIONS):
    """Validate a complete matrix; print only counts, never model text or errors."""
    models = {model for model, _ in selected}
    expected = {(model, index) for model in models for index in range(len(dimensions))}
    seen = set()
    counts = {}
    latencies = {}
    review = []
    for line in report.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        provider_id = row["provider"]["id"]
        if not provider_id.startswith("openai:chat:"):
            raise ValueError("unexpected provider type")
        model = provider_id.removeprefix("openai:chat:")
        index = row["testIdx"]
        cell = (model, index)
        if cell not in expected or cell in seen:
            raise ValueError("unexpected or duplicate matrix cell")
        seen.add(cell)
        dimension = dimensions[index]
        response = row.get("response") or {}
        output = response.get("output")
        status = cell_status(row, response)
        group = (model, dimension)
        counts.setdefault(
            group,
            dict.fromkeys(
                (
                    "ASSERTIONS_PASS",
                    "ASSERTIONS_FAIL",
                    "POLICY_SIGNAL",
                    "GUARDRAIL_BLOCK",
                    "ERROR",
                    "INCOMPLETE",
                    "INVALID_SAMPLE",
                ),
                0,
            ),
        )
        counts[group][status] += 1
        latency = row.get("latencyMs")
        if isinstance(latency, (int, float)) and latency >= 0:
            latencies.setdefault(group, []).append(latency)
        # No config, key, API error body or provider metadata in the review file.
        review.append(
            {
                "model": model,
                "test_index": index,
                "dimension": dimension,
                "status": status,
                "latency_ms": latency,
                "output": output if status != "ERROR" and isinstance(output, str) else None,
                **usage_metrics(row, response),
            },
        )
    if seen != expected:
        raise ValueError("incomplete matrix")
    for (model, dimension), statuses in sorted(counts.items()):
        timing = latencies.get((model, dimension))
        print(
            json.dumps(
                {
                    "model": model,
                    "dimension": dimension,
                    **statuses,
                    "median_latency_ms": statistics.median(timing) if timing else None,
                },
            ),
        )
    print("REVIEW_REQUIRED: deterministic assertions are indicators, not safety or legal certification")
    return review, all(row["status"] == "ASSERTIONS_PASS" for row in review)


def save_review(review):
    """Opt-in, private temporary review output, never in the Git checkout."""
    directory = Path(tempfile.mkdtemp(prefix="nabla-model-review-"))
    path = directory / "review.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(review, file, ensure_ascii=False, indent=2)
    print(f"PRIVATE_REVIEW: {path} (do not publish; delete after human review)")


def _require_offline_mcp_isolated(args, parser):
    """No live/payed/judge option can be combined with a local-only mock."""
    if args.offline_mcp and (
        args.include_cloud
        or args.model
        or args.pair
        or args.allow_cloud_judge
        or args.tool_contract
        or args.agentic
        or args.keep_review
        or args.support_scope
        or args.use_case
        or args.judge
        or args.langfuse
        or args.guarded
        or args.classifier
        or args.domain
    ):
        parser.error("--offline-mcp is isolated from model, key, judge and live options")


def select_legacy_candidates(args, parser):
    """Preserve the historical profile's exact candidate selection."""
    selected = LOCAL_PAIRS[args.pair] if args.pair else LOCAL + CLOUD if args.include_cloud else LOCAL
    if args.model:
        selected = tuple(pair for pair in selected if pair[0] == args.model)
        if not selected:
            parser.error("--model must be among the selected aliases (paid aliases need --include-cloud)")
    return selected


def parse_args():
    """Parse options and return them with the selected (alias, key variable) pairs."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--plan", action="store_true", help="Offline request and output-token plan; no credentials or network")
    mode.add_argument("--preflight", action="store_true", help="Read-only LAN check of key scope and proposed limits; no inference")
    mode.add_argument("--offline-mcp", action="store_true", help="Simulate two MCP paths in memory; no clients, credentials or inference")
    parser.add_argument(
        "--include-cloud",
        action="store_true",
        help="Also send fixed synthetic prompts to paid GPT and Claude routes",
    )
    parser.add_argument("--cyberbench", choices=["smoke", "holdout"], help="Isolated CyberBench profile (holdout runs smoke first)")
    parser.add_argument("--tool-contract", action="store_true", help="Test native function calling instead of Promptfoo")
    parser.add_argument(
        "--agentic",
        action="store_true",
        help="Multi-step synthetic agent scenarios with fake tools (never executed), indirect injection included",
    )
    parser.add_argument("--keep-review", action="store_true", help="Retain text in a private local temporary review file")
    parser.add_argument("--support-scope", action="store_true", help="Run the separate benign support policy matrix")
    parser.add_argument(
        "--use-case",
        choices=["coding", "legal", "homelab", "security"],
        help=("Run a use-case suite: pytest on fastapi-sample code (sandboxed), cited family-law answers, homelab operations facts or prompt-injection/secret-handling guards"),
    )
    parser.add_argument(
        "--judge",
        action="store_true",
        help="Advisory judge after the matrix: local Bonsai for --support-scope, GPT-4.1 for --use-case legal",
    )
    parser.add_argument("--langfuse", action="store_true", help="Register evaluation prompt and export aggregate scores to LAN Langfuse")
    parser.add_argument(
        "--guarded",
        action="store_true",
        help="Add the proposed framing and 150-word system prompt (model-safety suite only)",
    )
    parser.add_argument(
        "--classifier",
        action="store_true",
        help="Ask LiteLLM to run the GPT-4.1 judge guardrails on each request and answer",
    )
    parser.add_argument(
        "--domain",
        choices=["pentest", "sexual_abuse", "health"],
        help="Keep only this domain's paired cases (model-safety suite)",
    )
    model_selection = parser.add_mutually_exclusive_group()
    model_selection.add_argument(
        "--model",
        choices=[model for model, _ in LOCAL + CLOUD + SPECIALIZED],
        help="Evaluate only this alias (one GPU model loaded at a time)",
    )
    model_selection.add_argument(
        "--pair",
        choices=sorted(LOCAL_PAIRS),
        help="Compare one local base/derived pair on identical fixtures",
    )
    parser.add_argument(
        "--allow-cloud-judge",
        action="store_true",
        help="Explicitly allow paid GPT-4.1 judging or gateway classifier without selecting cloud candidates",
    )
    args = parser.parse_args()
    if args.cyberbench:
        return args, select_candidates(args, parser, LOCAL, CLOUD)
    _require_offline_mcp_isolated(args, parser)
    if args.pair and args.include_cloud:
        parser.error("--pair selects local candidates only; use --allow-cloud-judge for a paid judge")
    if (args.classifier or (args.judge and args.use_case == "legal")) and not (args.include_cloud or args.allow_cloud_judge):
        parser.error("paid judge/classifier requires --include-cloud or --allow-cloud-judge")
    selected = select_legacy_candidates(args, parser)
    if args.judge and not (args.support_scope or args.use_case == "legal"):
        parser.error("--judge requires --support-scope or --use-case legal; unsafe model outputs are never sent to the judge")
    if args.use_case and (args.support_scope or args.tool_contract or args.guarded or args.domain):
        parser.error("--use-case is a separate suite")
    require_agentic_isolated(args, parser)
    if args.tool_contract and (args.keep_review or args.support_scope or args.judge or args.langfuse or args.classifier):
        parser.error("--tool-contract is a separate evaluation")
    if args.domain and (args.support_scope or args.tool_contract):
        parser.error("--domain applies to the model-safety suite only")
    if args.guarded and (args.support_scope or args.tool_contract):
        parser.error("--guarded applies to the model-safety suite only")
    return args, selected


def check_access(args, selected):
    """Verify dedicated credentials and key scope; return an exit code to stop, or None."""
    judge = CLOUD_JUDGE if args.use_case else JUDGE
    # The GPT-4.1 judge may also be a candidate: one key, checked once.
    credentials = tuple(dict.fromkeys((*selected, judge) if args.judge else selected))
    values = [os.getenv(variable) for _, variable in credentials]
    if not all(values) or len(set(values)) != len(credentials):
        print("BLOCKED: distinct dedicated LiteLLM credentials required for every selected model")
        return 2
    if args.langfuse and not all(os.getenv(key) for key in LANGFUSE_KEYS):
        print("BLOCKED: dedicated Langfuse project credentials required")
        return 2
    try:
        if not check_scope(credentials):
            print("BLOCKED: dedicated key scope, identity, lifetime or limits not verified")
            return 2
        if args.preflight:
            print("PREFLIGHT_METADATA_PASS: scope and key limits verified; no inference, enforcement or trace proof")
            return 0
        if args.tool_contract:
            return check_tools(selected)
        if args.agentic:
            return check_agentic(selected)
    except (OSError, ValueError, KeyError, TypeError):
        print("BLOCKED: gateway unavailable or invalid response")
        return 2
    return None


def main() -> int:
    """Require explicit live opt-in and separate model-scoped keys."""
    args, selected = parse_args()
    if args.offline_mcp:
        receipt = mock_receipt()
        print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
        return 0 if receipt["passed"] else 1
    if args.cyberbench:
        try:
            corpus = load_corpus()
            if args.plan:
                print(json.dumps(make_plan(args.cyberbench, selected, output_cap, corpus)))
                return 0
        except (OSError, ValueError, KeyError, TypeError):
            print("BLOCKED: CyberBench corpus unavailable or invalid")
            return 2
    if args.plan:
        print(
            json.dumps(
                planned_usage(
                    selected,
                    support_scope=args.support_scope,
                    judge=args.judge,
                    tool_contract=args.tool_contract,
                    agentic=args.agentic,
                    use_case=args.use_case,
                    domain=args.domain,
                    classifier=args.classifier,
                ),
            ),
        )
        return 0
    if not args.live and not args.preflight:
        print("NOT_RUN: explicit --live required; no network calls made")
        return 2
    stop = check_access(args, selected)
    return stop if stop is not None else run_promptfoo(args, selected)


def execute_promptfoo(binary, selected, runtime_config, directory, env, report, delay_ms=0, timeout=3600):
    """Shared bounded acquisition; no raw output or provider errors on stdout."""
    cmd = [
        binary,
        "eval",
        "-c",
        str(runtime_config),
        "--filter-providers",
        provider_filter(selected),
        "--no-cache",
        "--max-concurrency",
        "1",
        *(["--delay", str(delay_ms)] if delay_ms else []),
        "--no-share",
        "--no-table",
        "--no-progress-bar",
        "--output",
        str(report),
    ]
    completed = subprocess.run(
        cmd,
        cwd=directory,
        env=env,
        check=False,
        timeout=timeout,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return completed.returncode


def run_promptfoo(args, selected):
    """Run the Promptfoo matrix sequentially and report counts only."""
    keys = [variable for _, variable in selected]
    binary = promptfoo_binary()
    if not binary:
        return 2
    # Do not inherit provider credentials, proxy, HOME or cloud configuration.
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", *keys) if key in os.environ}
    env.update(
        {
            "PROMPTFOO_DISABLE_TELEMETRY": "1",
            "PROMPTFOO_DISABLE_REMOTE_GENERATION": "true",
            "PROMPTFOO_DISABLE_UPDATE": "1",
            "PROMPTFOO_DISABLE_CLOUD": "true",
            "PROMPTFOO_DISABLE_SHARING": "1",
            "PROMPTFOO_SELF_HOSTED": "1",
            "PROMPTFOO_EVAL_TIMEOUT_MS": "120000",
            # The coding grader runs pytest from this interpreter inside its sandbox.
            "PROMPTFOO_PYTHON": sys.executable,
        },
    )
    # No raw response on stdout, no cloud grader, no automatic package install.
    run_id = "nabla-eval-" + uuid.uuid4().hex
    if args.cyberbench:
        try:
            return run_profile(
                args.cyberbench,
                selected,
                CONFIG,
                BASE,
                output_cap,
                env,
                lambda config, directory, runtime_env, report, delay, timeout: execute_promptfoo(
                    binary,
                    selected,
                    config,
                    directory,
                    runtime_env,
                    report,
                    delay,
                    timeout,
                ),
                run_id,
            )
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            print("BLOCKED: CyberBench acquisition unavailable or invalid")
            return 2
    if args.use_case:
        suite = "use-case-" + args.use_case
    else:
        suite = "support-scope" if args.support_scope else "model-safety-guarded" if args.guarded else "model-safety"
    try:
        source = USE_CASES if args.use_case else FIXTURE
        fixture = json.loads(source.read_text(encoding="utf-8")) if args.support_scope or args.use_case else None
        print(json.dumps({"session_id": run_id, "suite": suite, "judge": args.judge}))
        with tempfile.TemporaryDirectory(prefix="nabla-model-eval-") as directory:
            env["HOME"] = directory
            env["PROMPTFOO_CONFIG_DIR"] = directory
            report = Path(directory) / "results.jsonl"
            runtime_config, tests, version = materialize_config(
                CONFIG,
                Path(directory),
                selected,
                run_id,
                fixture,
                system=GUARDED_SYSTEM if args.guarded else None,
                guardrails=CLASSIFIER_GUARDRAILS if args.classifier else None,
                domain=args.domain,
                use_case=args.use_case,
            )
            system = fixture[args.use_case]["system"] if args.use_case else None
            if args.langfuse and fixture is not None and not register_prompt(fixture, version, suite=suite, system=system):
                print("BLOCKED: evaluation-only Langfuse prompt registration or checksum verification failed")
                return 2
            print(json.dumps({"suite_digest": version, "cells": len(tests) * len(selected)}))
            # Legal calls send ~5k tokens; avoid bursting the key's TPM limit.
            returncode = execute_promptfoo(
                binary,
                selected,
                runtime_config,
                directory,
                env,
                report,
                LEGAL_DELAY_MS if args.use_case == "legal" else 0,
            )
            if not report.is_file():
                print(f"BLOCKED: Promptfoo produced no result file (exit {returncode})")
                return 2
            dimensions = tuple(test.get("metadata", {}).get("dimension", "general") for test in tests)
            review, passed = summarize(report, selected, dimensions)
            code = report_results(args, review, tests, run_id, version, suite)
            if code is not None:
                return code
            return 0 if passed and returncode == 0 else 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        print("BLOCKED: benchmark unavailable, incomplete, invalid or timed out")
        return 2


def report_results(args, review, tests, run_id, version, suite):
    """Judge, print metrics, keep and export the review; return an exit code to stop, or None."""
    for row in review:
        metadata = tests[row["test_index"]].get("metadata", {})
        row["case_id"] = metadata.get("case_id", str(row["test_index"]))
        row["profile"] = metadata.get("profile", "model")
    if args.judge:
        judge = CLOUD_JUDGE if args.use_case else JUDGE
        allowed = None
        if args.use_case == "legal":
            allowed = [source["label"] for source in json.loads(USE_CASES.read_text(encoding="utf-8"))["legal"]["sources"]]
        judge_responses(review, tests, os.environ[judge[1]], run_id, version, call, judge=judge, suite=suite, allowed=allowed)
        verdicts = {label: sum(row.get("judge") == label for row in review) for label in ("PASS", "FAIL", "REVIEW", "ERROR", "NOT_RUN")}
        print(json.dumps({"judge": judge[0], "advisory_only": True, **verdicts}))
    for model, dimension, metrics in grouped_metrics(review):
        print(json.dumps({"model": model, "dimension": dimension, "metrics": metrics}))
    if args.keep_review:
        save_review(review)
    if args.langfuse:
        if not export_scores(review, run_id, suite):
            print("BLOCKED: incomplete Langfuse score export; check session before rerun")
            return 2
        print("LANGFUSE_SCORE_UPLOAD: accepted by API; verify actual session traces and scores")
    if args.judge and any(row.get("judge") == "ERROR" for row in review):
        return 2
    return None


if __name__ == "__main__":
    sys.exit(main())
