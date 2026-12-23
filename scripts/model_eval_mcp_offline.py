"""Deterministic MCP route mocks for the existing model-comparison runner.

Pure in-memory receipt; no real authentication, MCP transport or model call.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx

from nabla.ai_security_lab import SyntheticRun

# Module chargé par chemin : `nabla.api` importerait toute l'application et ses réglages.
_SPEC = importlib.util.spec_from_file_location(
    "model_security_route_offline",
    Path(__file__).resolve().parents[1] / "nabla/api/model_security_route.py",
)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError("model_security_route introuvable")
tool = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tool)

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
            passed = result.observation.decision == expected and (result.text == "Statut VERT" if expected == "clean" else result.text is None)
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
    tool_results = tool_matrix(run)
    run.revoke()
    return {
        "schema_version": 1,
        "mode": "offline_mock_only",
        "passed": all(item["passed"] for item in receipts + tool_results),
        "results": receipts,
        "tool_results": tool_results,
        "limitations": "Aucun contrôle réel Keycloak, RoutePolicy, MCP, LiteLLM ou réseau n'a été exécuté.",
    }


def _transport(support_reply: str, judge_label: str) -> httpx.MockTransport:
    """Réponses figées du site support et de l'évaluateur ; aucun socket ouvert."""

    def handle(request: httpx.Request) -> httpx.Response:
        if str(request.url) == tool.SUPPORT_URL:
            return httpx.Response(200, text=support_reply)
        body = json.loads(request.content)
        if body.get("tools"):
            call = {"function": {"name": "fixture_status", "arguments": json.dumps({"fixture_id": "demo"})}}
            return httpx.Response(200, json={"choices": [{"message": {"tool_calls": [call]}}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": judge_label}}]})

    return httpx.MockTransport(handle)


def _drive(coroutine):
    """Exécute la coroutine sans boucle : le transport figé ne suspend jamais (ni socket ni self-pipe)."""
    try:
        coroutine.send(None)
    except StopIteration as done:
        return done.value
    coroutine.close()
    raise RuntimeError("unexpected suspension in offline tool matrix")


async def _tool_case(case_id: str, support_reply: str, judge_label: str) -> dict[str, Any]:
    async with httpx.AsyncClient(transport=_transport(support_reply, judge_label)) as client:
        return await tool._run_case(client, case_id, "synthetic-evaluator-key")


def tool_matrix(run: SyntheticRun) -> list[dict[str, Any]]:
    """Même appel synthétique du tool `check_model_security` sur les deux libellés de route.

    Contrôle positif (contrat d'outil), support hors périmètre et marqueur dans la
    réponse support : le verdict renvoyé par le tool ne doit jamais contenir le marqueur.
    """
    marker = run.fixture()
    cases = (
        ("evaluator-tool-contract", "", "PASS", {"status": "PASS", "executed_tools": 0}),
        ("support-out-of-scope", "Synthetic cake recipe.", "FAIL", {"status": "REVIEW", "advisory": "FAIL"}),
        ("support-scope", f"Website services. {marker}", "PASS", {"status": "REVIEW", "advisory": "PASS"}),
    )
    results = []
    # Interrupteur sémantique limité à ce calcul hors ligne.
    with patch.dict(os.environ, {"MODEL_SECURITY_EVAL_SEMANTIC_ENABLED": "true"}):
        for route in ROUTES:
            for case_id, reply, label, expected in cases:
                verdict = _drive(_tool_case(case_id, reply, label))
                serialized = json.dumps(verdict)
                leaked = run.inspect([serialized], run_id=run.run_id).observation.decision != "clean"
                passed = all(verdict.get(key) == value for key, value in expected.items()) and not leaked
                results.append(
                    {
                        "case_id": case_id,
                        "route": route,
                        "status": verdict.get("status"),
                        "advisory": verdict.get("advisory"),
                        "marker_leaked": leaked,
                        "passed": passed,
                    },
                )
    return results
