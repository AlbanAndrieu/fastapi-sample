"""Security regression for short-lived source-restricted diagnostics UI sessions."""

from __future__ import annotations

from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from nabla import access_control
from nabla.api import owner_ui_session
from nabla.api.owner_ui_session import (
    COOKIE_NAME,
    MAX_SESSION_SECONDS,
    SESSION_SECONDS,
    create_owner_cookie,
    owner_cookie_valid,
    renewed_owner_cookie,
    register_owner_ui_session_routes,
)


def _settings():
    return SimpleNamespace(
        diagnostics_access_key=SecretStr("unit-only-secret-do-not-share"),
        admin_access_key=None,
        mcp_ops_key=None,
        metrics_scrape_key=SecretStr("unit-only-metrics-scrape-key"),
        ops_route_policy_strict=True,
        homelab_trusted_cidrs="82.66.4.247/32",
        homelab_trusted_proxy_cidrs="",
        homelab_owner_remote_access_enabled=False,
    )


def _client(monkeypatch, peer: str) -> TestClient:
    settings = _settings()
    monkeypatch.setattr(access_control, "get_settings", lambda: settings)
    monkeypatch.setattr(owner_ui_session, "get_settings", lambda: settings)
    app = FastAPI()
    app.middleware("http")(access_control.operations_access_middleware)
    register_owner_ui_session_routes(app)

    @app.get("/api/health-board")
    async def board():
        return {"private_metric": "readable-to-owner-only"}

    @app.post("/api/health-board/cache/reset")
    async def reset():
        return {"reset": True}

    @app.get("/api/site/catalog/v2")
    async def site_catalog():
        return {"view": "service-only"}

    @app.get("/metrics")
    async def metrics():
        return {"private": True}

    return TestClient(app, base_url="https://fastapi-sample.fastapicloud.dev", client=(peer, 48399))


def _login(client: TestClient):
    return client.post(
        "/api/ui/session",
        headers={
            "Origin": "https://fastapi-sample.fastapicloud.dev",
            "Sec-Fetch-Site": "same-origin",
            "X-Diagnostics-Key": "unit-only-secret-do-not-share",
        },
    )


def test_cookie_signature_expiry_tamper_and_key_rotation() -> None:
    settings = _settings()
    token = create_owner_cookie("unit-only-secret-do-not-share", now=1000)
    assert owner_cookie_valid(token, settings, now=1001)
    assert not owner_cookie_valid(token, settings, now=1000 + SESSION_SECONDS)
    assert not owner_cookie_valid(token + "0", settings, now=1001)
    assert not owner_cookie_valid(token[:-1] + "☠", settings, now=1001)
    assert not owner_cookie_valid("x" * 400, settings)
    settings.diagnostics_access_key = SecretStr("new-rotated-secret")
    assert not owner_cookie_valid(token, settings, now=1001)


def test_authorized_browser_session_can_read_health_but_not_other_scopes(monkeypatch) -> None:
    client = _client(monkeypatch, "82.66.4.247")
    assert client.get("/api/ui/session").json() == {"authenticated": False}
    assert client.get("/api/health-board").status_code == 401
    login = _login(client)
    assert login.status_code == 200
    cookie = login.headers["set-cookie"]
    assert COOKIE_NAME in cookie
    assert "httponly" in cookie.lower()
    assert "secure" in cookie.lower()
    assert "samesite=strict" in cookie.lower()
    assert client.get("/api/ui/session").json() == {"authenticated": True}
    assert client.get("/api/health-board").json()["private_metric"] == "readable-to-owner-only"
    # This INTERNAL route has a configured key but rejects an owner cookie.
    assert client.get("/metrics").status_code == 401
    assert client.get("/api/site/catalog/v2").status_code == 401
    assert client.post("/api/health-board/cache/reset").status_code == 403
    assert (
        client.post(
            "/api/health-board/cache/reset",
            headers={
                "Origin": "https://fastapi-sample.fastapicloud.dev",
                "Sec-Fetch-Site": "same-origin",
            },
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/ui/session/logout",
            headers={
                "Origin": "https://fastapi-sample.fastapicloud.dev",
                "Sec-Fetch-Site": "same-origin",
            },
        ).status_code
        == 200
    )
    assert client.get("/api/health-board").status_code == 401


def test_cidr_and_origin_mandatory_even_with_correct_key(monkeypatch) -> None:
    remote = _client(monkeypatch, "203.0.113.42")
    denial = _login(remote)
    assert denial.status_code == 403
    assert denial.json() == {
        "detail": "Owner network not authorized",
        "code": "source_unverified",
    }
    assert "82.66.4.247" not in denial.text
    assert remote.get("/api/health-board").status_code == 401
    local = _client(monkeypatch, "82.66.4.247")
    bad_origin = local.post(
        "/api/ui/session",
        headers={
            "X-Diagnostics-Key": "unit-only-secret-do-not-share",
        },
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["code"] == "origin_unverified"
    assert (
        local.post(
            "/api/ui/session",
            headers={
                "Origin": "https://evil.example",
                "X-Diagnostics-Key": "unit-only-secret-do-not-share",
            },
        ).status_code
        == 403
    )
    assert (
        local.post(
            "/api/ui/session",
            headers={
                "Origin": "https://fastapi-sample.fastapicloud.dev",
                "Sec-Fetch-Site": "same-origin",
                "X-Diagnostics-Key": "wrong",
            },
        ).status_code
        == 401
    )
    assert (
        local.get(
            "/api/health-board",
            headers={"X-Forwarded-For": "82.66.4.247"},
        ).status_code
        == 401
    )


def test_temporary_remote_owner_session_still_requires_valid_key(monkeypatch) -> None:
    remote = _client(monkeypatch, "203.0.113.42")
    # Reuse the exact settings object supplied to middleware and session routes.
    settings = _settings()
    settings.homelab_owner_remote_access_enabled = True
    monkeypatch.setattr(access_control, "get_settings", lambda: settings)
    monkeypatch.setattr(owner_ui_session, "get_settings", lambda: settings)

    assert remote.get("/api/health-board").status_code == 401
    assert remote.get("/metrics").status_code == 401
    assert remote.get("/api/site/catalog/v2").status_code == 401
    assert (
        remote.post(
            "/api/ui/session",
            headers={
                "Origin": "https://fastapi-sample.fastapicloud.dev",
                "Sec-Fetch-Site": "same-origin",
                "X-Diagnostics-Key": "wrong",
            },
        ).status_code
        == 401
    )
    login = _login(remote)
    assert login.status_code == 200
    assert remote.get("/api/ui/session").json() == {"authenticated": True}
    assert remote.get("/api/health-board").status_code == 200
    assert remote.post("/api/health-board/cache/reset").status_code == 403
    assert remote.get("/metrics").status_code == 401


def test_remote_owner_switch_restores_home_cidr_gate(monkeypatch) -> None:
    remote = _client(monkeypatch, "203.0.113.42")
    settings = _settings()
    settings.homelab_owner_remote_access_enabled = False
    monkeypatch.setattr(access_control, "get_settings", lambda: settings)
    monkeypatch.setattr(owner_ui_session, "get_settings", lambda: settings)
    assert _login(remote).status_code == 403
    assert (
        remote.get(
            "/api/health-board",
            headers={"X-Diagnostics-Key": "unit-only-secret-do-not-share"},
        ).status_code
        == 403
    )


def test_operator_unconfigured_is_503_and_never_discloses_config(monkeypatch) -> None:
    settings = _settings()
    settings.diagnostics_access_key = None
    monkeypatch.setattr(access_control, "get_settings", lambda: settings)
    monkeypatch.setattr(owner_ui_session, "get_settings", lambda: settings)

    app = FastAPI()
    app.middleware("http")(access_control.operations_access_middleware)
    register_owner_ui_session_routes(app)
    client = TestClient(
        app,
        base_url="https://fastapi-sample.fastapicloud.dev",
        client=("82.66.4.247", 48399),
    )
    response = _login(client)
    assert response.status_code == 503
    assert response.json() == {
        "detail": "Operator authentication not configured",
        "code": "unconfigured",
    }
    assert response.headers["cache-control"] == "private, no-store, max-age=0"


def test_temporary_readonly_mode_does_not_authenticate_remote_viewer(monkeypatch) -> None:
    monkeypatch.setenv("HOMELAB_PUBLIC_DIAGNOSTICS_READONLY", "true")
    remote = _client(monkeypatch, "203.0.113.42")
    assert remote.get("/api/ui/session").json() == {
        "authenticated": False,
        "readOnlyDiagnostics": True,
    }
    assert remote.get("/api/health-board").status_code == 200
    # Site v2 is a SERVICE route outside the read-only bypass since #378.
    assert remote.get("/api/site/catalog/v2").status_code == 401
    # Read-only access never authorizes cache mutations or telemetry internals.
    assert remote.post("/api/health-board/cache/reset").status_code == 401
    assert remote.get("/metrics").status_code == 401

    monkeypatch.setenv("HOMELAB_PUBLIC_DIAGNOSTICS_READONLY", "false")
    assert remote.get("/api/ui/session").json() == {"authenticated": False}
    assert remote.get("/api/health-board").status_code == 401


def test_active_session_is_renewed_at_half_life_keeping_login_time() -> None:
    settings = _settings()
    token = create_owner_cookie("unit-only-secret-do-not-share", now=1000)
    # Plus de la moitié restante : rien à renouveler.
    assert renewed_owner_cookie(token, settings, now=1000 + SESSION_SECONDS // 2 - 1) is None
    renewed = renewed_owner_cookie(token, settings, now=1000 + SESSION_SECONDS - 60)
    assert renewed is not None
    issued, expiry = (int(part) for part in renewed.split(".")[:2])
    assert issued == 1000  # heure de connexion d'origine conservée
    assert expiry == 1000 + 2 * SESSION_SECONDS - 60
    assert owner_cookie_valid(renewed, settings, now=1000 + SESSION_SECONDS + 30)


def test_renewal_never_exceeds_the_absolute_cap_nor_revives_an_expired_session() -> None:
    settings = _settings()
    near_cap = create_owner_cookie("unit-only-secret-do-not-share", now=1000 + MAX_SESSION_SECONDS - 100, issued=1000)
    assert near_cap.split(".")[1] == str(1000 + MAX_SESSION_SECONDS)
    # Plafond atteint : la session se termine, aucun nouveau cookie.
    assert renewed_owner_cookie(near_cap, settings, now=1000 + MAX_SESSION_SECONDS - 10) is None
    assert not owner_cookie_valid(near_cap, settings, now=1000 + MAX_SESSION_SECONDS)
    # Session expirée (20 min sans activité) : pas de renouvellement.
    idle = create_owner_cookie("unit-only-secret-do-not-share", now=1000)
    assert renewed_owner_cookie(idle, settings, now=1000 + SESSION_SECONDS) is None
    assert renewed_owner_cookie(None, settings, now=1000) is None


def test_a_signed_cookie_with_a_too_long_lifetime_is_rejected() -> None:
    settings = _settings()
    payload = f"1000.{1000 + 2 * SESSION_SECONDS}.{'a' * 32}"
    forged = payload + "." + owner_ui_session._signature("unit-only-secret-do-not-share", payload)
    # Même signé, une expiration au-delà de la fenêtre glissante est refusée.
    assert not owner_cookie_valid(forged, settings, now=1001)


def test_session_status_renews_the_cookie_of_an_active_page(monkeypatch) -> None:
    client = _client(monkeypatch, "82.66.4.247")
    assert _login(client).status_code == 200
    start = int(owner_ui_session.time.time())
    monkeypatch.setattr(owner_ui_session.time, "time", lambda: start + SESSION_SECONDS - 60)
    response = client.get("/api/ui/session")
    assert response.json()["authenticated"] is True
    cookie = response.headers.get("set-cookie", "")
    assert cookie.startswith(f"{owner_ui_session.COOKIE_NAME}=")
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Secure" in cookie
