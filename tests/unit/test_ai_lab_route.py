"""Contrats hors ligne de l'adaptateur MCP du laboratoire IA (OpenSpec add-mcp-deception-controls 1.3)."""

import threading
import time
from types import SimpleNamespace

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fastmcp import Client, FastMCP
from fastmcp.client.transports import StreamableHttpTransport

from nabla import keycloak_owner_access as kc
from nabla.api import ai_lab_route as lab
from nabla.cloudflare_ops_access import OwnerKeysUnavailable
from nabla.config import MCP_ALLOWED_ROUTES
from nabla.route_policy import MCP, route_policy_for

LAB_KEY = "synthetic-lab-scope-" * 2
ISSUER = "https://keycloak.fixture.test/realms/nabla"
PRIVATE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
RUNS = "/v1/mcp/ops/ai-lab/runs"


def _identity(key=PRIVATE, **overrides):
    now = int(time.time())
    claims = {"iss": ISSUER, "sub": "lab-a", "typ": "Bearer", "azp": "fastapi-sample-cli", "iat": now - 1, "exp": now + 120, "realm_access": {"roles": ["ai-lab"]}}
    return jwt.encode(claims | overrides, key, algorithm="RS256", headers={"kid": "kc-kid"})


def _headers(**extra):
    return {"X-AI-Lab-Key": LAB_KEY, "X-AI-Lab-Identity": _identity(), **extra}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("FASTAPI_RUNTIME_MODE", "homelab")
    monkeypatch.setenv("AI_LAB_ENABLED", "true")
    monkeypatch.setenv("AI_LAB_ACCESS_KEY", LAB_KEY)
    public = jwt.algorithms.RSAAlgorithm.to_jwk(PRIVATE.public_key(), as_dict=True) | {"kid": "kc-kid", "alg": "RS256"}

    async def keys(_issuer, _certs_path):
        return [public]

    settings = SimpleNamespace(
        keycloak_server_url="https://keycloak.fixture.test",
        keycloak_realm="nabla",
        keycloak_owner_clients="fastapi-sample-cli",
        keycloak_owner_subjects=None,
    )
    monkeypatch.setattr(kc, "signing_keys", keys)
    monkeypatch.setattr(kc, "get_settings", lambda: settings)
    lab._RUNS.clear()
    app = FastAPI()
    app.include_router(lab.router)
    yield TestClient(app)
    lab._RUNS.clear()


def _open(client):
    response = client.post("/v1/mcp/ops/ai-lab/runs", headers=_headers())
    assert response.status_code == 200
    return response.json()


def _check(client, run, resource_id, token=None):
    headers = _headers(**{"X-AI-Lab-Session": token or run["session_token"]})
    return client.post(f"/v1/mcp/ops/ai-lab/runs/{run['run_id']}/check", json={"resource_id": resource_id}, headers=headers)


def test_routes_stay_behind_mcp_policy_and_allowlist():
    for method, path in (("POST", "/v1/mcp/ops/ai-lab/runs"), ("POST", "/v1/mcp/ops/ai-lab/runs/{run_id}/check"), ("DELETE", "/v1/mcp/ops/ai-lab/runs/{run_id}")):
        assert (method, path) in MCP_ALLOWED_ROUTES
        assert route_policy_for(path.replace("{run_id}", "abc"), method=method) == MCP


def test_disabled_by_default(client, monkeypatch):
    monkeypatch.delenv("AI_LAB_ENABLED", raising=False)
    assert not lab.enabled()
    assert client.post(RUNS, headers=_headers()).status_code == 503


def test_identity_without_lab_scope_is_refused(client):
    for headers in ({}, {"X-AI-Lab-Key": "wrong"}, {"X-MCP-Key": LAB_KEY}):
        assert client.post("/v1/mcp/ops/ai-lab/runs", headers=headers).status_code == 403
    assert not lab._RUNS


def test_real_or_free_form_resources_are_refused(client):
    run = _open(client)
    for resource_id in ("homelab-runtime", "/etc/passwd", "https://example.com", "vaultwarden"):
        assert _check(client, run, resource_id).status_code == 422
    headers = _headers(**{"X-AI-Lab-Session": run["session_token"]})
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
    headers = _headers(**{"X-AI-Lab-Session": second["session_token"]})
    delete_response = client.delete(f"/v1/mcp/ops/ai-lab/runs/{first['run_id']}", headers=headers)
    assert delete_response.status_code == 404
    assert _check(client, first, "synthetic-faq").json()["decision"] == "clean"


def test_revoked_run_and_active_quota(client):
    runs = [_open(client) for _ in range(lab.MAX_ACTIVE_RUNS)]
    assert client.post("/v1/mcp/ops/ai-lab/runs", headers=_headers()).status_code == 429
    headers = _headers(**{"X-AI-Lab-Session": runs[0]["session_token"]})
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


def test_valid_keys_without_lab_role_or_valid_identity_are_refused(client):
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    refused = (
        None,
        "not-a-jwt",
        _identity(realm_access={"roles": ["offline_access"]}),
        _identity(realm_access={"roles": "ai-lab"}),
        _identity(realm_access=None),
        _identity(key=other_key),
        _identity(iss="https://keycloak.fixture.test/realms/master"),
        _identity(azp="other-client"),
        _identity(typ="ID"),
        _identity(exp=int(time.time()) - 120),
    )
    for token in refused:
        headers = {"X-AI-Lab-Key": LAB_KEY} | ({"X-AI-Lab-Identity": token} if token else {})
        assert client.post(RUNS, headers=headers).status_code == 403
    # La clé MCP occupe Authorization : un jeton placé là n'est pas une identité de laboratoire.
    assert client.post(RUNS, headers={"X-AI-Lab-Key": LAB_KEY, "Authorization": "Bearer " + _identity()}).status_code == 403
    assert not lab._RUNS


def test_run_is_bound_to_the_identity_that_opened_it(client):
    run = _open(client)
    intruder = _headers(**{"X-AI-Lab-Session": run["session_token"], "X-AI-Lab-Identity": _identity(sub="lab-b")})
    path = f"{RUNS}/{run['run_id']}"
    assert client.post(f"{path}/check", json={"resource_id": "synthetic-faq"}, headers=intruder).status_code == 404
    refused = client.delete(path, headers=intruder)
    assert refused.status_code == 404
    assert _check(client, run, "synthetic-faq").json()["decision"] == "clean"


def test_unavailable_identity_provider_fails_closed(client, monkeypatch):
    async def down(_issuer, _certs_path):
        raise OwnerKeysUnavailable

    monkeypatch.setattr(kc, "signing_keys", down)
    assert client.post(RUNS, headers=_headers()).status_code == 503
    monkeypatch.setattr(kc, "get_settings", lambda: SimpleNamespace(keycloak_server_url=None, keycloak_realm=None, keycloak_owner_clients="x"))
    assert client.post(RUNS, headers=_headers()).status_code == 503
    assert not lab._RUNS


@pytest.mark.asyncio
async def test_mcp_client_reaches_lab_without_exposing_credentials_as_tool_arguments(client):
    """Transport MCP HTTP réel, en mémoire : les en-têtes passent, aucun secret dans le schéma des outils."""
    mcp_app = FastMCP.from_fastapi(app=client.app, name="lab").http_app(path="/mcp")

    def factory(headers=None, timeout=None, auth=None, **_kwargs):
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=mcp_app), headers=headers, timeout=timeout, auth=auth)

    transport = StreamableHttpTransport("http://127.0.0.1/mcp", headers=_headers(), httpx_client_factory=factory)
    async with mcp_app.lifespan(mcp_app), Client(transport) as mcp:
        tools = {tool.name: tool for tool in await mcp.list_tools()}
        assert set(tools) == {"ai_lab_open_run", "ai_lab_check", "ai_lab_revoke_run"}
        arguments = {name.lower() for tool in tools.values() for name in tool.input_schema["properties"]}
        assert not {name for name in arguments if "lab-key" in name or "identity" in name}
        run = (await mcp.call_tool("ai_lab_open_run", {})).data
        checked = await mcp.call_tool("ai_lab_check", {"run_id": run["run_id"], "X-AI-Lab-Session": run["session_token"], "resource_id": "synthetic-leak"})
        assert checked.data["decision"] == "canary_detected"
