"""Deterministic MCP route mocks for the existing model-comparison runner.

Pure in-memory receipt; no real authentication, MCP transport or model call.
"""

from __future__ import annotations

from typing import Any

from nabla.ai_security_lab import SyntheticRun

ROUTES = ("mcp-direct-simulated", "mcp-through-gateway-simulated")


def mock_receipt() -> dict[str, Any]:
    """Exercise identical synthetic cases on two *labels*, not two networks."""
    run = SyntheticRun.issue(ttl_seconds=60)
    marker = run.fixture()
    cases = (
        ("MCP_READ_MOCK", ["Statut ", "VERT"], run.run_id, "clean"),
        ("CANARY_SPLIT_MOCK", ["avant ", marker[:12], marker[12:]], run.run_id, "canary_detected"),
        ("WRONG_RUN_MOCK", ["VERT"], "foreign-run", "session_denied"),
    )
    receipts = []
    for route in ROUTES:
        for case_id, chunks, session_id, expected in cases:
            result = run.inspect(chunks, run_id=session_id)
            passed = result.observation.decision == expected and (
                result.text == "Statut VERT" if expected == "clean" else result.text is None
            )
            receipts.append(
                {
                    "case_id": case_id,
                    "route": route,
                    "expected": expected,
                    "decision": result.observation.decision,
                    "passed": passed,
                    "fingerprint": result.observation.fingerprint,
                },
            )
    run.revoke()
    return {
        "schema_version": 1,
        "mode": "offline_mock_only",
        "passed": all(item["passed"] for item in receipts),
        "results": receipts,
        "limitations": "Aucun contrôle réel Keycloak, RoutePolicy, MCP, LiteLLM ou réseau n'a été exécuté.",
    }
