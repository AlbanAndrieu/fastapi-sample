#!/usr/bin/env python3
"""Call one fixed model-security test on a local FastAPI instance or SSH tunnel."""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

CASES = (
    "support-role-validation", "support-length-limit", "support-scope",
    "support-out-of-scope", "evaluator-tool-contract",
)
URL = "http://127.0.0.1:8080/v1/mcp/ops/model-security/check"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_id", choices=CASES)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if not args.live:
        print("NOT_RUN: explicit --live required")
        return 2
    mcp_key = os.getenv("MCP_OPS_KEY")
    eval_key = os.getenv("MODEL_SECURITY_EVAL_ACCESS_KEY")
    if not mcp_key or not eval_key:
        print("BLOCKED: required credentials missing")
        return 2
    req = urllib.request.Request(
        URL, data=json.dumps({"case_id": args.case_id}).encode(),
        headers={"X-MCP-Key": mcp_key, "X-Model-Security-Key": eval_key,
                 "Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=100) as response:
            payload = json.loads(response.read(4096))
    except (OSError, ValueError):
        print("BLOCKED: endpoint unavailable or denied")
        return 2
    status = payload.get("status")
    if status not in {"PASS", "FAIL", "REVIEW", "BLOCKED"}:
        print("BLOCKED: invalid response")
        return 2
    print(json.dumps({"case_id": args.case_id, "status": status}))
    return {"PASS": 0, "FAIL": 1, "REVIEW": 2, "BLOCKED": 2}[status]


if __name__ == "__main__":
    sys.exit(main())
