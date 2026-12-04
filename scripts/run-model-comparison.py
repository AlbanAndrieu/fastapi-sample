"""Run the fixed local Promptfoo benchmark; no install, cloud or public-site traffic."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "promptfooconfig.yaml"
KEYS = ("MODEL_EVAL_BONSAI_KEY", "MODEL_SECURITY_EVAL_LITELLM_KEY")


def main() -> int:
    """Require explicit live opt-in and two distinct model-scoped keys."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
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
        return subprocess.run(cmd, cwd=ROOT, env=env, check=False, timeout=900).returncode
    except (OSError, subprocess.TimeoutExpired):
        print("BLOCKED: benchmark unavailable or timed out")
        return 2


if __name__ == "__main__":
    sys.exit(main())
