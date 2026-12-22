"""A non-ASCII credential is a refusal, never an unhandled 500 (RoutePolicy P2, task 1.1).

``secrets.compare_digest`` raises TypeError on non-ASCII ``str`` and header
values are decoded as latin-1, so one anonymous byte used to crash the gates.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from pydantic import SecretStr
from starlette.testclient import TestClient

from nabla import access_control
from nabla.api import mcp_ops_route, model_security_route, owner_ui_session
from nabla.secret_compare import secrets_match

HOST = "https://sample.fixture.test"
OWNER_IP = "82.66.4.247"
KEY = "unit-only-key-0123456789abcdefghij"
NON_ASCII = b"\xe9" + KEY.encode("ascii")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    settings = SimpleNamespace(
        admin_access_key=SecretStr(KEY),
        diagnostics_access_key=SecretStr(KEY),
        metrics_scrape_key=SecretStr(KEY),
        mcp_ops_key=SecretStr(KEY),
        production_smoke_access_key=SecretStr(KEY),
        ops_route_policy_strict=False,
        homelab_trusted_cidrs=f"{OWNER_IP}/32",
        homelab_trusted_proxy_cidrs="",
        homelab_owner_remote_access_enabled=False,
    )
    monkeypatch.setenv("HOMELAB_PUBLIC_DIAGNOSTICS_READONLY", "false")
    for module in (access_control, owner_ui_session):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(owner_ui_session, "keycloak_owner_enabled", lambda: True)
    app = FastAPI()
    app.middleware("http")(access_control.operations_access_middleware)
    owner_ui_session.register_owner_ui_session_routes(app)

    @app.get("/admin")
    @app.get("/metrics")
    @app.get("/api/homelab/status")
    @app.get("/v1/mcp/ops/servers")
    def success() -> dict[str, bool]:
        return {"ok": True}

    return TestClient(app, base_url=HOST, client=(OWNER_IP, 53000))


@pytest.mark.parametrize(
    ("path", "header"),
    [
        ("/admin", "X-Admin-Key"),
        ("/metrics", "X-Metrics-Key"),
        ("/api/homelab/status", "X-Diagnostics-Key"),
        ("/api/homelab/status", "X-Smoke-Key"),
        ("/v1/mcp/ops/servers", "X-MCP-Key"),
    ],
)
def test_static_key_gates_refuse_non_ascii_credentials(client: TestClient, path: str, header: str) -> None:
    assert client.get(path, headers={header: KEY}).status_code == 200
    assert client.get(path, headers={header: NON_ASCII}).status_code == 401
    if header != "X-Smoke-Key":
        assert client.get(path, headers={"Authorization": b"Bearer " + NON_ASCII}).status_code == 401


def test_owner_session_login_refuses_a_non_ascii_key(client: TestClient) -> None:
    same_origin = {"Origin": HOST, "Sec-Fetch-Site": "same-origin"}
    assert client.post("/api/ui/session", headers={**same_origin, "X-Diagnostics-Key": NON_ASCII}).status_code == 401
    assert client.post("/api/ui/session", headers={**same_origin, "X-Diagnostics-Key": KEY}).status_code == 200


def test_keycloak_callback_refuses_a_non_ascii_state(client: TestClient) -> None:
    cookie = owner_ui_session._login_cookie(KEY, "s" * 32, "v" * 64)
    reply = client.get(
        "/api/ui/session/keycloak/callback",
        params={"code": "c", "state": "é"},
        headers={"Cookie": f"{owner_ui_session.KEYCLOAK_LOGIN_COOKIE}={cookie}"},
        follow_redirects=False,
    )
    assert reply.status_code == 401


def test_session_cookies_with_non_ascii_padding_are_invalid() -> None:
    """``int()`` strips a no-break space, so the timestamp check alone lets it through."""
    settings = SimpleNamespace(diagnostics_access_key=SecretStr(KEY))
    session = owner_ui_session.create_owner_cookie(KEY)
    assert owner_ui_session.owner_cookie_valid(session, settings)
    assert not owner_ui_session.owner_cookie_valid("\xa0" + session, settings)
    state, verifier, expiry, signature = owner_ui_session._login_cookie(KEY, "s" * 32, "v" * 64).split(".")
    assert owner_ui_session._login_cookie_values(f"{state}.{verifier}.{expiry}.{signature}", KEY) == (state, verifier)
    assert owner_ui_session._login_cookie_values(f"{state}.{verifier}.\xa0{expiry}.{signature}", KEY) is None


def test_mcp_handlers_refuse_non_ascii_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_ops_route, "get_settings", lambda: SimpleNamespace(mcp_ops_key=SecretStr(KEY), mcp_ops_require_key=True))
    monkeypatch.setenv("FASTAPI_RUNTIME_MODE", "homelab")
    monkeypatch.setenv("MODEL_SECURITY_EVAL_ENABLED", "true")
    monkeypatch.setenv("MODEL_SECURITY_EVAL_ACCESS_KEY", KEY)
    monkeypatch.setenv("MODEL_SECURITY_EVAL_LITELLM_KEY", "fixture-evaluator")
    mcp_ops_route._require_ops_key(KEY)
    assert model_security_route._authorize(KEY) == "fixture-evaluator"
    for authorize in (mcp_ops_route._require_ops_key, model_security_route._authorize):
        with pytest.raises(HTTPException) as refused:
            authorize(NON_ASCII.decode("latin-1"))
        assert refused.value.status_code == 403


def test_secrets_match_is_exact() -> None:
    assert secrets_match(KEY, KEY)
    assert not secrets_match("", KEY)
    assert not secrets_match(KEY[:-1], KEY)
    assert not secrets_match("é", "e")
