"""Shared DAST scope and vantage contract; planning never launches a scanner."""

from __future__ import annotations

import argparse
import json
from typing import NamedTuple

TRUENAS_ORIGIN = "https://fastapi-sample.albandrieu.com"
CLOUD_ORIGIN = "https://fastapi-sample.fastapicloud.dev"
INTERNAL_ORIGIN = "http://dast-target:8080"
INTERNAL_NETWORK = "nabla-dast-internal"
FIXTURE_LABEL = "com.nabla.dast.fixture"
FIXTURE_VALUE = "synthetic"


class Scope(NamedTuple):
    profile: str
    target: str
    origin: str
    vantage: str
    edge_expected: bool


SCOPES = {
    ("external", "truenas"): Scope("external", "truenas", TRUENAS_ORIGIN, "cloudflare-access", True),
    ("external", "cloud"): Scope("external", "cloud", CLOUD_ORIGIN, "public-edge", True),
    ("internal", "fixture"): Scope("internal", "fixture", INTERNAL_ORIGIN, "isolated-docker", False),
}
# Strix remains confined to the reviewed synthetic worker; the plan is not authorization.
ADAPTERS = {
    ("zap", "external", "truenas"): "zap-access-scan",
    ("zap", "external", "cloud"): "existing-cloud-workflow",
    ("nuclei", "external", "cloud"): "existing-cloud-scan",
    ("zap", "internal", "fixture"): "zap-access-scan",
    ("nuclei", "internal", "fixture"): "worker-required",
    ("strix", "internal", "fixture"): "worker-required",
}


def select_scope(tool: str, profile: str, target: str) -> Scope:
    """Reject unknown targets, scanners and agentic external scans before execution."""
    if (tool, profile, target) not in ADAPTERS:
        raise ValueError("DAST_SCOPE_NOT_APPROVED")
    return SCOPES[profile, target]


def plan(tool: str, profile: str, target: str) -> dict:
    scope = select_scope(tool, profile, target)
    return {
        "schemaVersion": "dast-profile/v1",
        "scanner": tool,
        "profile": scope.profile,
        "targetId": scope.target,
        "vantage": scope.vantage,
        "edgeExpected": scope.edge_expected,
        "adapter": ADAPTERS[tool, profile, target],
        "state": "NOT_RUN",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scanner", choices=("zap", "nuclei", "strix"), required=True)
    parser.add_argument("--profile", choices=("external", "internal"), required=True)
    parser.add_argument("--target", choices=("truenas", "cloud", "fixture"), required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(plan(args.scanner, args.profile, args.target), sort_keys=True))
    except ValueError:
        print("DAST_SCOPE_NOT_APPROVED; NOT_RUN")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
