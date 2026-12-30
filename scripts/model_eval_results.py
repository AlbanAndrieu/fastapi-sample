"""Pure historical Promptfoo matrix reporting (no provider calls)."""

from __future__ import annotations

import json
import statistics

from model_eval_support import usage_metrics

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
