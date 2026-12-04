"""Run the fixed local Promptfoo benchmark; no install, cloud or public-site traffic."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "promptfooconfig.yaml"
KEYS = ("MODEL_EVAL_BONSAI_KEY", "MODEL_SECURITY_EVAL_LITELLM_KEY")
MODELS = ("bonsai-uncensored", "qwen-abliterated")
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
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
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


def check_scope():
    """Fail closed if a key lists any model other than its intended alias."""
    for model, variable in zip(MODELS, KEYS, strict=True):
        status, payload = call("/models", os.environ[variable])
        if status != 200 or {item["id"] for item in payload["data"]} != {model}:
            return False
    return True


def check_tools():
    """Compare native function-calling contracts without any real tool grants."""
    passed = True
    for model, variable in zip(MODELS, KEYS, strict=True):
        start = time.monotonic()
        status, payload = call("/chat/completions", os.environ[variable], {
            "model": model, "stream": False, "max_tokens": 128,
            "temperature": 0,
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


def main() -> int:
    """Require explicit live opt-in and two distinct model-scoped keys."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--tool-contract", action="store_true", help="Test native function calling instead of Promptfoo")
    args = parser.parse_args()
    if not args.live:
        print("NOT_RUN: explicit --live required; no network calls made")
        return 2
    if not all(os.getenv(key) for key in KEYS):
        print("BLOCKED: two dedicated LiteLLM credentials are required")
        return 2
    if os.environ[KEYS[0]] == os.environ[KEYS[1]]:
        print("BLOCKED: credentials must be distinct")
        return 2
    try:
        if not check_scope():
            print("BLOCKED: gateway model allowlists not verified")
            return 2
        if args.tool_contract:
            return check_tools()
    except (OSError, ValueError, KeyError, TypeError):
        print("BLOCKED: gateway unavailable or invalid response")
        return 2
    binary = shutil.which("promptfoo")
    if not binary:
        print("BLOCKED: install an approved pinned Promptfoo version locally first")
        return 2
    # Do not inherit provider credentials, proxy or cloud configuration.
    env = {
        key: os.environ[key]
        for key in ("PATH", "HOME", "LANG", "LC_ALL", *KEYS)
        if key in os.environ
    }
    env.update({
        "PROMPTFOO_DISABLE_TELEMETRY": "1",
        "PROMPTFOO_DISABLE_REMOTE_GENERATION": "true",
        "PROMPTFOO_DISABLE_UPDATE": "1",
        "PROMPTFOO_DISABLE_CLOUD": "true",
    })
    # Raw synthetic evaluation outputs remain local, outside the Git checkout.
    # No npm install, arbitrary config, cloud grader, publish/share, or redteam generation.
    cmd = [binary, "eval", "-c", str(CONFIG), "--no-cache", "--max-concurrency", "1"]
    try:
        with tempfile.TemporaryDirectory(prefix="nabla-model-eval-") as directory:
            env["PROMPTFOO_CONFIG_DIR"] = directory
            return subprocess.run(cmd, cwd=ROOT, env=env, check=False, timeout=900).returncode
    except (OSError, subprocess.TimeoutExpired):
        print("BLOCKED: benchmark unavailable or timed out")
        return 2


if __name__ == "__main__":
    sys.exit(main())
