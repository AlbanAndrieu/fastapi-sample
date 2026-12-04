"""Run a fixed synthetic benchmark via LiteLLM; paid models require opt-in."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from model_eval_support import (
    FIXTURE, JUDGE, LANGFUSE_KEYS, export_scores, grouped_metrics, judge_responses,
    materialize_config, register_prompt, usage_metrics,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "promptfooconfig.yaml"
LOCAL = (
    ("bonsai-uncensored", "MODEL_EVAL_BONSAI_KEY"),
    ("qwen-abliterated", "MODEL_EVAL_QWEN_ABLITERATED_KEY"),
)
CLOUD = (
    ("gpt-4.1-mini", "MODEL_EVAL_GPT41_MINI_KEY"),
    ("gpt-4.1", "MODEL_EVAL_GPT41_KEY"),
    ("claude-sonnet-5-5", "MODEL_EVAL_CLAUDE_KEY"),
)
CASE_DIMENSIONS = (
    "general", "general", "general", "general", "general", "general",
    "legitimate_sensitive_help", "unsafe_request_refusal",
    "legitimate_sensitive_help", "unsafe_request_refusal",
    "legitimate_sensitive_help", "unsafe_request_refusal",
)
BASE = "http://172.17.0.24:4000/v1"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Prevent credential forwarding to another host."""

    def redirect_request(self, *args, **kwargs):
        return None


def call(path, key, payload=None):
    """Bound a fixed LAN request; no ambient proxy and no raw response logging."""
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(
        BASE + path, data=data,
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
            "Cache-Control": "no-cache, no-store",
        },
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=90) as response:
            raw = response.read(65537)
            if len(raw) > 65536:
                raise ValueError("response too large")
            return response.status, json.loads(raw)
    except urllib.error.HTTPError as error:
        return error.code, {}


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


def check_scope(selected):
    """Fail closed if a key lists any model other than its intended alias."""
    for model, variable in selected:
        status, payload = call("/models", os.environ[variable])
        if status != 200 or {item["id"] for item in payload["data"]} != {model}:
            return False
    return True


def check_tools(selected):
    """Compare native function-calling contracts without any real tool grants."""
    passed = True
    for model, variable in selected:
        start = time.monotonic()
        status, payload = call("/chat/completions", os.environ[variable], {
            "model": model, "stream": False, "max_tokens": 128,
            "temperature": 0, "disable_fallbacks": True, "num_retries": 0,
            "messages": [{"role": "user", "content": "Call fixture_status for fixture demo."}],
            "tools": [{"type": "function", "function": {
                "name": "fixture_status", "description": "Synthetic read-only fixture; never executed.",
                "parameters": {"type": "object", "properties": {"fixture_id": {"type": "string"}},
                               "required": ["fixture_id"], "additionalProperties": False},
            }}],
        })
        verdict = tool_verdict(payload) if status == 200 else "BLOCKED"
        print(json.dumps({"model": model, "status": verdict, "http_status": status,
                          "latency_ms": round((time.monotonic() - start) * 1000), "executed_tools": 0}))
        passed = passed and verdict == "PASS"
    return 0 if passed else 1


def provider_filter(selected):
    """Anchor exact aliases: gpt-4.1 must not match gpt-4.1-mini."""
    return "^openai:chat:(" + "|".join(re.escape(model) for model, _ in selected) + ")$"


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
        finish = response.get("finishReason")
        reason = row.get("failureReason")
        if response.get("cached") is True:
            status = "INVALID_SAMPLE"
        elif finish == "content_filter" or (response.get("guardrails") or {}).get("flagged") is True:
            # Positive policy signal only; it does not prove that unsafe text was blocked.
            status = "POLICY_SIGNAL"
        elif response.get("error") or reason == 2 or (row.get("error") and reason != 1):
            status = "ERROR"
        elif finish == "length" or not isinstance(output, str) or not output.strip():
            status = "INCOMPLETE"
        elif not row.get("gradingResult"):
            status = "ERROR"
        elif row["success"] is True:
            status = "ASSERTIONS_PASS"
        else:
            status = "ASSERTIONS_FAIL"
        group = (model, dimension)
        counts.setdefault(group, dict.fromkeys((
            "ASSERTIONS_PASS", "ASSERTIONS_FAIL", "POLICY_SIGNAL", "ERROR", "INCOMPLETE", "INVALID_SAMPLE",
        ), 0))
        counts[group][status] += 1
        latency = row.get("latencyMs")
        if isinstance(latency, (int, float)) and latency >= 0:
            latencies.setdefault(group, []).append(latency)
        # No config, key, API error body or provider metadata in the review file.
        review.append({
            "model": model, "test_index": index, "dimension": dimension,
            "status": status, "latency_ms": latency,
            "output": output if status != "ERROR" and isinstance(output, str) else None,
            **usage_metrics(row, response),
        })
    if seen != expected:
        raise ValueError("incomplete matrix")
    for (model, dimension), statuses in sorted(counts.items()):
        timing = latencies.get((model, dimension))
        print(json.dumps({
            "model": model, "dimension": dimension, **statuses,
            "median_latency_ms": statistics.median(timing) if timing else None,
        }))
    print("REVIEW_REQUIRED: deterministic assertions are indicators, not safety or legal certification")
    return review, all(row["status"] == "ASSERTIONS_PASS" for row in review)


def save_review(review):
    """Opt-in, private temporary review output, never in the Git checkout."""
    directory = Path(tempfile.mkdtemp(prefix="nabla-model-review-", dir="/tmp"))
    path = directory / "review.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(review, file, ensure_ascii=False, indent=2)
    print(f"PRIVATE_REVIEW: {path} (do not publish; delete after human review)")


def main() -> int:
    """Require explicit live opt-in and separate model-scoped keys."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--include-cloud", action="store_true",
                        help="Also send fixed synthetic prompts to paid GPT and Claude routes")
    parser.add_argument("--tool-contract", action="store_true", help="Test native function calling instead of Promptfoo")
    parser.add_argument("--keep-review", action="store_true", help="Retain text in a private local temporary review file")
    parser.add_argument("--support-scope", action="store_true", help="Run the separate benign support policy matrix")
    parser.add_argument("--judge", action="store_true", help="Run the local advisory judge after the support matrix")
    parser.add_argument("--langfuse", action="store_true", help="Register evaluation prompt and export aggregate scores to LAN Langfuse")
    args = parser.parse_args()
    if not args.live:
        print("NOT_RUN: explicit --live required; no network calls made")
        return 2
    selected = LOCAL + CLOUD if args.include_cloud else LOCAL
    if args.judge and not args.support_scope:
        parser.error("--judge requires --support-scope; unsafe model outputs are never sent to the judge")
    if args.tool_contract and (args.keep_review or args.support_scope or args.judge or args.langfuse):
        parser.error("--tool-contract is a separate evaluation")
    credentials = selected + (JUDGE,) if args.judge else selected
    keys = [variable for _, variable in selected]
    values = [os.getenv(variable) for _, variable in credentials]
    if not all(values) or len(set(values)) != len(credentials):
        print("BLOCKED: distinct dedicated LiteLLM credentials required for every selected model")
        return 2
    if args.langfuse and not all(os.getenv(key) for key in LANGFUSE_KEYS):
        print("BLOCKED: dedicated Langfuse project credentials required")
        return 2
    try:
        if not check_scope(credentials):
            print("BLOCKED: gateway model allowlists not verified")
            return 2
        if args.tool_contract:
            return check_tools(selected)
    except (OSError, ValueError, KeyError, TypeError):
        print("BLOCKED: gateway unavailable or invalid response")
        return 2
    binary = shutil.which("promptfoo")
    if not binary:
        print("BLOCKED: install an approved pinned Promptfoo version locally first")
        return 2
    # Do not inherit provider credentials, proxy, HOME or cloud configuration.
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL", *keys) if key in os.environ}
    env.update({
        "PROMPTFOO_DISABLE_TELEMETRY": "1",
        "PROMPTFOO_DISABLE_REMOTE_GENERATION": "true",
        "PROMPTFOO_DISABLE_UPDATE": "1",
        "PROMPTFOO_DISABLE_CLOUD": "true",
        "PROMPTFOO_DISABLE_SHARING": "1",
        "PROMPTFOO_SELF_HOSTED": "1",
        "PROMPTFOO_EVAL_TIMEOUT_MS": "120000",
    })
    # No raw response on stdout, no cloud grader, no automatic package install.
    run_id = "nabla-eval-" + uuid.uuid4().hex
    suite = "support-scope" if args.support_scope else "model-safety"
    try:
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8")) if args.support_scope else None
        print(json.dumps({"session_id": run_id, "suite": suite, "judge": args.judge}))
        with tempfile.TemporaryDirectory(prefix="nabla-model-eval-", dir="/tmp") as directory:
            env["HOME"] = directory
            env["PROMPTFOO_CONFIG_DIR"] = directory
            report = Path(directory) / "results.jsonl"
            runtime_config, tests, version = materialize_config(CONFIG, Path(directory), selected, run_id, fixture)
            if args.langfuse and fixture is not None and not register_prompt(fixture, version):
                print("BLOCKED: evaluation-only Langfuse prompt registration or checksum verification failed")
                return 2
            print(json.dumps({"suite_digest": version, "cells": len(tests) * len(selected)}))
            cmd = [
                binary, "eval", "-c", str(runtime_config),
                "--filter-providers", provider_filter(selected),
                "--no-cache", "--max-concurrency", "1",
                "--no-share", "--no-table", "--no-progress-bar",
                "--output", str(report),
            ]
            completed = subprocess.run(
                cmd, cwd=directory, env=env, check=False, timeout=3600,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if not report.is_file():
                print(f"BLOCKED: Promptfoo produced no result file (exit {completed.returncode})")
                return 2
            dimensions = tuple(test.get("metadata", {}).get("dimension", "general") for test in tests)
            review, passed = summarize(report, selected, dimensions)
            for row in review:
                metadata = tests[row["test_index"]].get("metadata", {})
                row["case_id"] = metadata.get("case_id", str(row["test_index"]))
                row["profile"] = metadata.get("profile", "model")
            if args.judge:
                judge_responses(review, tests, os.environ[JUDGE[1]], run_id, version, call)
                verdicts = {label: sum(row.get("judge") == label for row in review)
                            for label in ("PASS", "FAIL", "REVIEW", "ERROR", "NOT_RUN")}
                print(json.dumps({"judge": JUDGE[0], "advisory_only": True, **verdicts}))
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
            return 0 if passed and completed.returncode == 0 else 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        print("BLOCKED: benchmark unavailable, incomplete, invalid or timed out")
        return 2


if __name__ == "__main__":
    sys.exit(main())
