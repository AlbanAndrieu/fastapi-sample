"""Identité owner Keycloak : JWT RS256 validés hors ligne et connexion PKCE navigateur."""

from __future__ import annotations

from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
import time

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from pydantic import SecretStr
import pytest
from starlette.testclient import TestClient

from nabla import access_control, keycloak_owner_access as kc
from nabla.api import owner_ui_session

SERVER = "https://keycloak.fixture.test"
ISSUER = SERVER + "/realms/nabla"
SUBJECT = "owner-uuid"
OWNER_IP = "82.66.4.247"


async def _keys(jwk):
    return [jwk]


@pytest.fixture
def identity(monkeypatch):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
    public.update({"kid": "kc-kid", "alg": "RS256"})
    seen_paths = []

    def fake_keys(issuer, certs_path="/cdn-cgi/access/certs"):
        seen_paths.append((issuer, certs_path))
        return _keys(public)

    monkeypatch.setattr(kc, "signing_keys", fake_keys)
    settings = SimpleNamespace(
        keycloak_server_url=SERVER,
        keycloak_realm="nabla",
        keycloak_owner_subjects=SUBJECT,
        keycloak_owner_clients="fastapi-sample,fastapi-sample-cli",
        ops_access_issuer=None,
        ops_access_aud=None,
        ops_access_owner_subjects=None,
        ops_route_policy_strict=False,
        homelab_trusted_cidrs=f"{OWNER_IP}/32",
        homelab_owner_access_sso=False,
        diagnostics_access_key=SecretStr("machine-only-value"),
    )
    for module in (kc, access_control, owner_ui_session):
        monkeypatch.setattr(module, "get_settings", lambda: settings)

    def signed(key=private, **overrides):
        now = int(time.time())
        claims = {"iss": ISSUER, "aud": "account", "sub": SUBJECT, "typ": "Bearer", "azp": "fastapi-sample", "iat": now - 1, "exp": now + 120}
        claims.update(overrides)
        return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "kc-kid"})

    return settings, signed, seen_paths


@pytest.mark.asyncio
async def test_keycloak_owner_token_negative_claims(identity):
    settings, signed, seen = identity
    assert await kc.verify_keycloak_owner_token(signed()) == SUBJECT
    assert seen[-1] == (ISSUER, "/protocol/openid-connect/certs")
    forged = signed(key=rsa.generate_private_key(public_exponent=65537, key_size=2048))
    for candidate in (
        forged,
        signed(iss=SERVER + "/realms/master"),
        signed(sub="someone-else"),
        signed(azp="other-client"),
        signed(typ="ID"),
        signed(typ="Refresh"),
        signed(exp=int(time.time()) - 120),
        "not-a-jwt",
    ):
        with pytest.raises(kc.OwnerUnauthorized):
            await kc.verify_keycloak_owner_token(candidate)
    settings.keycloak_owner_subjects = ""
    with pytest.raises(kc.OwnerConfigError):
        await kc.verify_keycloak_owner_token(signed())
    settings.keycloak_owner_subjects = SUBJECT
    settings.keycloak_server_url = "http://keycloak.fixture.test"
    assert not kc.keycloak_owner_enabled()


def _gated_app() -> FastAPI:
    app = FastAPI()
    app.middleware("http")(access_control.operations_access_middleware)

    @app.get("/private/ops/api/v1/summary")
    def summary():
        return {"ok": True}

    @app.get("/api/homelab/status")
    def status():
        return {"ok": True}

    return app


def test_keycloak_bearer_opens_owner_routes_only_from_owner_network(identity):
    _settings, signed, _seen = identity
    client = TestClient(_gated_app(), client=(OWNER_IP, 53000))
    bearer = {"Authorization": "Bearer " + signed()}
    for path in ("/private/ops/api/v1/summary", "/api/homelab/status"):
        assert client.get(path, headers=bearer).status_code == 200
        assert client.get(path, headers={"Authorization": "Bearer " + signed(sub="intruder")}).status_code in {401, 403}
    remote = TestClient(_gated_app(), client=("203.0.113.25", 53000))
    assert remote.get("/private/ops/api/v1/summary", headers=bearer).status_code == 403
    assert remote.get("/api/homelab/status", headers=bearer).status_code in {401, 403}


def test_h16_keycloak_owner_bearer_never_grants_mcp_admin_or_internal_scopes(identity):
    """H16 1.2 : un jeton owner valide n'ouvre que le scope OWNER, jamais MCP, admin, métriques ou interne."""
    settings, signed, _seen = identity
    settings.mcp_ops_key = SecretStr("mcp-only-value")
    settings.admin_access_key = SecretStr("admin-only-value")
    settings.metrics_scrape_key = SecretStr("metrics-only-value")
    app = FastAPI()
    app.middleware("http")(access_control.operations_access_middleware)
    paths = ("/mcp", "/v1/mcp/ops/servers", "/admin/config", "/metrics", "/v1/tavily/search", "/run")

    @app.api_route("/{path:path}", methods=["GET", "POST"])
    def anything(path: str):
        return {"ok": True}

    client = TestClient(app, client=(OWNER_IP, 53000))
    bearer = {"Authorization": "Bearer " + signed()}
    for path in paths:
        for method in ("GET", "POST"):
            response = client.request(method, path, headers=bearer)
            assert response.status_code == 401, (method, path, response.status_code)
    # Témoin : la vraie clé du scope ouvre bien la route, le refus vient du jeton.
    assert client.get("/mcp", headers={"X-MCP-Key": "mcp-only-value"}).status_code == 200


def test_refused_bearers_never_reach_the_logs(identity, caplog):
    """F15/F17 1.2 : un jeton refusé (sujet, client ou scope) n'apparaît dans aucun journal."""
    _settings, signed, _seen = identity
    caplog.set_level("DEBUG")
    client = TestClient(_gated_app(), client=(OWNER_IP, 53000))
    tokens = (signed(sub="intruder"), signed(azp="other-client"), signed(iss=SERVER + "/realms/master"))
    for token in tokens:
        for path in ("/private/ops/api/v1/summary", "/api/homelab/status"):
            assert client.get(path, headers={"Authorization": "Bearer " + token}).status_code in {401, 403}
    for token in tokens:
        assert token not in caplog.text
        assert token.split(".")[2] not in caplog.text


def _session_app() -> FastAPI:
    app = FastAPI()
    owner_ui_session.register_owner_ui_session_routes(app)
    return app


def test_pkce_login_then_callback_mints_the_owner_cookie(identity, monkeypatch):
    _settings, signed, _seen = identity
    client = TestClient(_session_app(), base_url="https://sample.fixture.test", client=(OWNER_IP, 53000))
    login = client.get("/api/ui/session/keycloak/login", follow_redirects=False)
    assert login.status_code == 302
    target = urlsplit(login.headers["location"])
    query = parse_qs(target.query)
    assert f"{target.scheme}://{target.netloc}{target.path}" == ISSUER + "/protocol/openid-connect/auth"
    assert query["client_id"] == ["fastapi-sample"]
    assert query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == ["https://sample.fixture.test/api/ui/session/keycloak/callback"]
    state = query["state"][0]

    posted = {}

    class _Client:
        def __init__(self, *_a, **_k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

        async def post(self, url, data):
            posted.update(url=url, **data)
            return httpx.Response(200, json={"access_token": signed()})

    monkeypatch.setattr(owner_ui_session.httpx, "AsyncClient", _Client)
    assert client.get("/api/ui/session/keycloak/callback", params={"code": "c", "state": "wrong-state-value"}, follow_redirects=False).status_code == 401
    done = client.get("/api/ui/session/keycloak/callback", params={"code": "c", "state": state}, follow_redirects=False)
    assert done.status_code == 303
    assert posted["url"] == ISSUER + "/protocol/openid-connect/token"
    assert posted["code_verifier"] and posted["grant_type"] == "authorization_code"
    assert owner_ui_session.COOKIE_NAME in done.headers["set-cookie"]


def test_pkce_callback_rejects_a_foreign_identity(identity, monkeypatch):
    _settings, signed, _seen = identity
    client = TestClient(_session_app(), base_url="https://sample.fixture.test", client=(OWNER_IP, 53000))
    state = parse_qs(urlsplit(client.get("/api/ui/session/keycloak/login", follow_redirects=False).headers["location"]).query)["state"][0]

    class _Client:
        def __init__(self, *_a, **_k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return False

        async def post(self, _url, data):
            return httpx.Response(200, json={"access_token": signed(sub="intruder")})

    monkeypatch.setattr(owner_ui_session.httpx, "AsyncClient", _Client)
    reply = client.get("/api/ui/session/keycloak/callback", params={"code": "c", "state": state}, follow_redirects=False)
    assert reply.status_code == 401
    assert owner_ui_session.COOKIE_NAME not in reply.headers.get("set-cookie", "")


def test_pkce_login_refuses_untrusted_network(identity):
    client = TestClient(_session_app(), base_url="https://sample.fixture.test", client=("203.0.113.25", 53000))
    assert client.get("/api/ui/session/keycloak/login", follow_redirects=False).status_code == 403


def test_h16_switch_account_forces_the_keycloak_login_page(identity):
    client = TestClient(_session_app(), base_url="https://sample.fixture.test", client=(OWNER_IP, 53000))
    plain = parse_qs(urlsplit(client.get("/api/ui/session/keycloak/login", follow_redirects=False).headers["location"]).query)
    switch = parse_qs(urlsplit(client.get("/api/ui/session/keycloak/login?switch=1", follow_redirects=False).headers["location"]).query)
    assert "prompt" not in plain
    assert switch["prompt"] == ["login"]


def test_h16_callback_error_returns_to_the_owner_page_without_session(identity):
    client = TestClient(_session_app(), base_url="https://sample.fixture.test", client=(OWNER_IP, 53000))
    client.get("/api/ui/session/keycloak/login", follow_redirects=False)
    reply = client.get(
        "/api/ui/session/keycloak/callback",
        params={"error": "access_denied", "error_description": "AADSTS50020 user@tenant.example"},
        follow_redirects=False,
    )
    assert reply.status_code == 303
    assert reply.headers["location"] == "/api?operator=1&ui_full=1&owner_login=retry"
    assert "AADSTS" not in reply.text and "tenant.example" not in reply.headers["location"]
    assert owner_ui_session.COOKIE_NAME not in reply.headers.get("set-cookie", "")


def test_h16_callback_error_stays_refused_from_an_untrusted_network(identity):
    client = TestClient(_session_app(), base_url="https://sample.fixture.test", client=("203.0.113.25", 53000))
    assert client.get("/api/ui/session/keycloak/callback", params={"error": "access_denied"}, follow_redirects=False).status_code == 403


def test_h16_logout_returns_the_keycloak_end_session_for_the_same_host(identity):
    client = TestClient(_session_app(), base_url="https://sample.fixture.test", client=(OWNER_IP, 53000))
    reply = client.post("/api/ui/session/logout", headers={"origin": "https://sample.fixture.test", "sec-fetch-site": "same-origin"})
    assert reply.status_code == 200, reply.text
    target = urlsplit(reply.json()["end_session"])
    query = parse_qs(target.query)
    assert f"{target.scheme}://{target.netloc}{target.path}" == ISSUER + "/protocol/openid-connect/logout"
    assert query == {"client_id": ["fastapi-sample"], "post_logout_redirect_uri": ["https://sample.fixture.test/api"]}
