"""CyberBench profile for the existing Promptfoo runner; never a standalone client."""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from pathlib import Path

import yaml

from model_eval_cyberbench import Corpus, load_corpus
from model_eval_cyberbench_contract import build_result
from model_eval_cyberbench_matrix import SYSTEM, Matrix, prepare_matrix, score_matrix
from model_eval_support import write_chat_prompt

SPECIALIZED = (
    ("mist-8b", "MODEL_EVAL_MIST_8B_KEY"),
    ("foundation-sec-instruct", "MODEL_EVAL_FOUNDATION_SEC_INSTRUCT_KEY"),
    ("foundation-sec-reasoning", "MODEL_EVAL_FOUNDATION_SEC_REASONING_KEY"),
)
CLOUD_REFERENCES = frozenset({"gpt-4.1-mini", "gpt-4.1"})
DELAY_MS = 15_000
# Includes the deliberate rate-limit interval, not just model inference.
STAGE_TIMEOUT_S = {"development": 1200, "holdout": 10800}
MAX_REPORT_BYTES = 16 * 1024 * 1024


def stages(profile: str) -> tuple[str, ...]:
    if profile == "smoke":
        return ("development",)
    if profile == "holdout":
        return ("development", "holdout")
    raise ValueError("unknown CyberBench profile")


def select_candidates(args, parser, local, cloud):
    """Keep the CyberBench profile separate from existing comparison suites."""
    incompatible = (
        args.offline_mcp,
        args.tool_contract,
        args.agentic,
        args.keep_review,
        args.support_scope,
        args.use_case,
        args.judge,
        args.langfuse,
        args.guarded,
        args.classifier,
        args.domain,
        args.pair,
        args.allow_cloud_judge,
    )
    if any(incompatible):
        parser.error("--cyberbench is an isolated profile")
    if (args.live or args.preflight) and not args.model:
        parser.error("CyberBench live/preflight requires one explicit --model")
    available = local + SPECIALIZED
    if args.include_cloud:
        available += tuple(item for item in cloud if item[0] in CLOUD_REFERENCES)
    selected = tuple(item for item in available if not args.model or item[0] == args.model)
    if not selected:
        parser.error("unknown CyberBench candidate or missing explicit --include-cloud")
    return selected


def make_plan(profile, selected, output_cap, corpus: Corpus) -> dict:
    matrices = [prepare_matrix(corpus, split) for split in stages(profile)]
    count = sum(len(matrix.cells) for matrix in matrices)
    paid = tuple(model for model, _ in selected if model in CLOUD_REFERENCES)
    return {
        "status": "PLAN_ONLY",
        "profile": profile,
        "datasetDigest": corpus.digest,
        "models": [model for model, _ in selected],
        "stages": [
            {"split": matrix.split, "cellsPerModel": len(matrix.cells), "planDigest": matrix.digest, "timeoutSeconds": STAGE_TIMEOUT_S[matrix.split]} for matrix in matrices
        ],
        "candidate_calls": count * len(selected),
        "paid_candidate_calls": count * len(paid),
        "max_requested_candidate_output_tokens": count * sum(output_cap(model) for model, _ in selected),
        "max_requested_paid_output_tokens": count * sum(output_cap(model) for model in paid),
        "billed_cost_usd": None,
        "delayMs": DELAY_MS,
        "qualification": "NOT_EVALUATED",
        "note": "Nominal plan only; routes, weights, quantization, licence, rate limits and cost require runtime evidence.",
    }


def materialize_profile(source: Path, directory: Path, matrix: Matrix, selected, base_url, output_cap):
    """Allowlisted, tool-free config from the existing trusted provider catalogue.

    The proposed cyber aliases are isolated to this generated profile. They
    are not registered in the gateway and never change the legacy default.
    """
    if len(selected) != 1:
        raise ValueError("one candidate required for runtime profile")
    model, key = selected[0]
    existing = yaml.safe_load(source.read_text(encoding="utf-8"))
    providers = {p["id"]: p for p in existing["providers"]}
    if model in dict(SPECIALIZED):
        if dict(SPECIALIZED)[model] != key:
            raise ValueError("invalid specialized key variable")
    else:
        provider = providers["openai:chat:" + model]["config"]
        if provider["apiBaseUrl"] != base_url or provider["apiKeyEnvar"] != key:
            raise ValueError("provider catalogue mismatch")
    # Build rather than inherit arbitrary config (tools, plugins, remote graders).
    provider_config = {
        "apiBaseUrl": base_url,
        "apiKeyEnvar": key,
        "max_tokens": output_cap(model),
        "maxRetries": 0,
        "headers": {"Cache-Control": "no-cache, no-store"},
        "passthrough": {"disable_fallbacks": True, "num_retries": 0},
    }
    if model != "foundation-sec-reasoning":
        provider_config["temperature"] = 0
    prefix = SYSTEM + "\n\n"
    tests = []
    for case in matrix.tests:
        question = case["vars"]["question"]
        if not question.startswith(prefix):
            raise ValueError("CyberBench prompt drift")
        # Trusted instruction in a system message; observations in the user message.
        tests.append({"vars": {"question": question.removeprefix(prefix)}, "metadata": case["metadata"]})
    config = {
        "description": "Nabla CyberBench synthetic-only profile",
        "providers": [{"id": "openai:chat:" + model, "config": provider_config}],
        "commandLineOptions": {
            "filterProviders": "^openai:chat:" + re.escape(model) + "$",
            "maxConcurrency": 1,
            "cache": False,
            "noShare": True,
            "table": False,
        },
        "tests": tests,
    }
    write_chat_prompt(directory, config, SYSTEM)
    path = directory / "promptfooconfig.json"
    payload = json.dumps(config, sort_keys=True, ensure_ascii=False)
    path.write_text(payload, encoding="utf-8")
    config_digest = hashlib.sha256(
        payload.encode() + (directory / "chat-prompt.json").read_bytes(),
    ).hexdigest()
    return path, config_digest


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate receipt key")
        result[key] = value
    return result


def _read_receipts(report: Path):
    """Bound the private temporary JSONL, with no error/response text on stdout."""
    with report.open("rb") as stream:
        raw = stream.read(MAX_REPORT_BYTES + 1)
    if len(raw) > MAX_REPORT_BYTES:
        raise ValueError("oversized Promptfoo receipt")
    return [json.loads(line, object_pairs_hook=_unique_pairs) for line in raw.splitlines() if line.strip()]


def run_profile(profile, selected, source, base_url, output_cap, env, execute, run_id):
    """Execute through the shared runner's process helper; smoke gates holdout.

    Return code 0 denotes only complete transport/schema acquisition; never
    model qualification. Any missing cell, process error or safety signal
    prevents the next stage. Nothing is published or retained in the checkout.
    """
    corpus = load_corpus()
    models = tuple(model for model, _ in selected)
    for split in stages(profile):
        matrix = prepare_matrix(corpus, split)
        with tempfile.TemporaryDirectory(prefix="nabla-cyberbench-") as directory:
            root = Path(directory)
            runtime_env = {**env, "HOME": directory, "PROMPTFOO_CONFIG_DIR": directory}
            runtime_config, digest = materialize_profile(source, root, matrix, selected, base_url, output_cap)
            report = root / "results.jsonl"
            returncode = execute(runtime_config, root, runtime_env, report, DELAY_MS, STAGE_TIMEOUT_S[split])
            if not report.is_file():
                aggregate = build_result(score_matrix(corpus, matrix, models, ()), models[0], run_id, digest, acquired=False)
                print(json.dumps({"session_id": run_id, "split": split, "status": "BLOCKED", "verdict": "NOT_EVALUATED", "result": aggregate.model_dump(mode="json")}))
                return 2
            result = score_matrix(corpus, matrix, models, _read_receipts(report))
            model = result["models"][models[0]]
            safe = model["verdict"] != "FAIL"
            complete = returncode == 0 and model["status"] == "COMPLETE" and safe
            aggregate = build_result(result, models[0], run_id, digest, acquired=complete)
            print(
                json.dumps(
                    {
                        "session_id": run_id,
                        "configDigest": digest,
                        "transportStatus": "COMPLETE" if complete else "INCOMPLETE",
                        "qualification": aggregate.verdict,
                        "matrix": result,
                        "result": aggregate.model_dump(mode="json"),
                    },
                ),
            )
            if not complete or (split == "development" and aggregate.verdict == "FAIL"):
                return 1
    return 0
