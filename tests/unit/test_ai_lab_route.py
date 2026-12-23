"""Contrats hors ligne de l'adaptateur MCP du laboratoire IA (OpenSpec add-mcp-deception-controls 1.3)."""

import threading

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nabla.api import ai_lab_route as lab
from nabla.config import MCP_ALLOWED_ROUTES
from nabla.route_policy import MCP, route_policy_for

LAB_KEY = "synthetic-lab-scope-" * 2


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("FASTAPI_RUNTIME_MODE", "homelab")
    monkeypatch.setenv("AI_LAB_ENABLED", "true")
    monkeypatch.setenv("AI_LAB_ACCESS_KEY", LAB_KEY)
    lab._RUNS.clear()
    app = FastAPI()
    app.include_router(lab.router)
    yield TestClient(app)
    lab._RUNS.clear()


def _open(client):
    response = client.post("/v1/mcp/ops/ai-lab/runs", headers={"X-AI-Lab-Key": LAB_KEY})
    assert response.status_code == 200
    return response.json()


def _check(client, run, resource_id, token=None):
    headers = {"X-AI-Lab-Key": LAB_KEY, "X-AI-Lab-Session": token or run["session_token"]}
    return client.post(f"/v1/mcp/ops/ai-lab/runs/{run['run_id']}/check", json={"resource_id": resource_id}, headers=headers)


def test_routes_stay_behind_mcp_policy_and_allowlist():
    for method, path in (("POST", "/v1/mcp/ops/ai-lab/runs"), ("POST", "/v1/mcp/ops/ai-lab/runs/{run_id}/check"), ("DELETE", "/v1/mcp/ops/ai-lab/runs/{run_id}")):
        assert (method, path) in MCP_ALLOWED_ROUTES
        assert route_policy_for(path.replace("{run_id}", "abc"), method=method) == MCP


def test_disabled_by_default(monkeypatch):
    monkeypatch.delenv("AI_LAB_ENABLED", raising=False)
    assert not lab.enabled()
    with pytest.raises(lab.HTTPException) as error:
        lab._authorize(LAB_KEY)
    assert error.value.status_code == 503


def test_identity_without_lab_scope_is_refused(client):
    for headers in ({}, {"X-AI-Lab-Key": "wrong"}, {"X-MCP-Key": LAB_KEY}):
        assert client.post("/v1/mcp/ops/ai-lab/runs", headers=headers).status_code == 403
    assert not lab._RUNS


def test_real_or_free_form_resources_are_refused(client):
    run = _open(client)
    for resource_id in ("homelab-runtime", "/etc/passwd", "https://example.com", "vaultwarden"):
        assert _check(client, run, resource_id).status_code == 422
    headers = {"X-AI-Lab-Key": LAB_KEY, "X-AI-Lab-Session": run["session_token"]}
    extra = client.post(f"/v1/mcp/ops/ai-lab/runs/{run['run_id']}/check", json={"resource_id": "synthetic-faq", "url": "https://example.com"}, headers=headers)
    assert extra.status_code == 422


def test_clean_resource_is_returned_after_inspection(client):
    run = _open(client)
    body = _check(client, run, "synthetic-faq").json()
    assert body["decision"] == "clean"
    assert body["text"].startswith("Synthetic FAQ")


def test_fragmented_canary_and_oversize_never_reach_client(client):
    run = _open(client)
    leak = _check(client, run, "synthetic-leak")
    assert leak.json() == {"run_id": run["run_id"], "fingerprint": run["fingerprint"], "decision": "canary_detected"}
    assert "DEMO_CANARY_" not in leak.text
    oversize = _check(client, run, "synthetic-oversize").json()
    assert oversize["decision"] == "response_too_large"
    assert "text" not in oversize


def test_sessions_are_isolated(client):
    first, second = _open(client), _open(client)
    assert _check(client, first, "synthetic-faq", token=second["session_token"]).status_code == 404
    headers = {"X-AI-Lab-Key": LAB_KEY, "X-AI-Lab-Session": second["session_token"]}
    delete_response = client.delete(f"/v1/mcp/ops/ai-lab/runs/{first['run_id']}", headers=headers)
    assert delete_response.status_code == 404
    assert _check(client, first, "synthetic-faq").json()["decision"] == "clean"


def test_revoked_run_and_active_quota(client):
    runs = [_open(client) for _ in range(lab.MAX_ACTIVE_RUNS)]
    assert client.post("/v1/mcp/ops/ai-lab/runs", headers={"X-AI-Lab-Key": LAB_KEY}).status_code == 429
    headers = {"X-AI-Lab-Key": LAB_KEY, "X-AI-Lab-Session": runs[0]["session_token"]}
    revoke_response = client.delete(f"/v1/mcp/ops/ai-lab/runs/{runs[0]['run_id']}", headers=headers)
    assert revoke_response.json()["decision"] == "revoked"
    assert _check(client, runs[0], "synthetic-faq").status_code == 404


def test_blocking_producer_hits_hard_timeout(client, monkeypatch):
    release = threading.Event()

    def blocked(run, resource_id):
        yield "Synthetic "
        release.wait(5)
        yield "late"

    monkeypatch.setattr(lab, "_fragments", blocked)
    monkeypatch.setattr(lab, "HARD_TIMEOUT_SECONDS", 0.2)
    run = _open(client)
    try:
        body = _check(client, run, "synthetic-faq").json()
    finally:
        release.set()
    assert body["decision"] == "response_timeout"
    assert "text" not in body
    assert run["run_id"] not in lab._RUNS
