"""Short-lived HttpOnly authentication for the FastAPI owner diagnostics UI.

Never store DIAGNOSTICS_ACCESS_KEY in a cookie, page or localStorage.
Owner CIDR is enforced unless the explicitly temporary remote-access switch is enabled.
"""

from __future__ import annotations

import base64
import hmac
import re
import secrets
import time
from hashlib import sha256
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import SecretStr

from nabla.api.navigation import NavigationAuth
from nabla.api.runtime_environment import homelab_runtime_detected
from nabla.cloudflare_ops_access import OwnerConfigError, OwnerKeysUnavailable, OwnerUnauthorized, verify_owner_token
from nabla.config_settings import get_settings
from nabla.diagnostics_readonly_mode import public_diagnostics_readonly_enabled
from nabla.homelab_trusted_ip import owner_source_permitted
from nabla.keycloak_owner_access import (
    BROWSER_CLIENT_ID,
    keycloak_owner_enabled,
    keycloak_owner_settings,
    verify_keycloak_owner_token,
)
from nabla.secret_compare import secrets_match

COOKIE_NAME = "__Host-nabla-ops"
SESSION_SECONDS = 1200
# Renouvellement glissant : 20 min d'inactivité ferment la session, jamais plus de 8 h depuis la connexion.
MAX_SESSION_SECONDS = 8 * 3600
_DENY_HEADERS = {
    "Cache-Control": "private, no-store, max-age=0",
    "Pragma": "no-cache",
    "X-Robots-Tag": "noindex, nofollow",
}
_TOKEN_NONCE = re.compile(r"^[0-9a-f]{32}$")
_TOKEN_SIGNATURE = re.compile(r"^[0-9a-f]{64}$")
KEYCLOAK_LOGIN_COOKIE = "__Host-nabla-kc"
KEYCLOAK_LOGIN_SECONDS = 600
_CALLBACK_PATH = "/api/ui/session/keycloak/callback"
_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?$")
_URLSAFE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")


def _secret(settings: object) -> str | None:
    value = getattr(settings, "diagnostics_access_key", None)
    return value.get_secret_value() if isinstance(value, SecretStr) else None


def _signature(secret: str, payload: str) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        ("nabla:owner-ui-session:v1:" + payload).encode("utf-8"),
        sha256,
    ).hexdigest()


def create_owner_cookie(secret: str, *, now: int | None = None, issued: int | None = None) -> str:
    current = int(time.time()) if now is None else now
    # issued garde l'heure de connexion d'origine pour borner le renouvellement.
    issued = current if issued is None else issued
    expiry = min(current + SESSION_SECONDS, issued + MAX_SESSION_SECONDS)
    payload = f"{issued}.{expiry}.{secrets.token_hex(16)}"
    return payload + "." + _signature(secret, payload)


def owner_cookie_valid(token: str | None, settings: object, *, now: int | None = None) -> bool:
    if not token or len(token) > 180:
        return False
    secret = _secret(settings)
    if not secret:
        return False
    parts = token.split(".")
    if len(parts) != 4 or not _TOKEN_NONCE.fullmatch(parts[2]) or not _TOKEN_SIGNATURE.fullmatch(parts[3]):
        return False
    try:
        issued, expiry = int(parts[0]), int(parts[1])
    except ValueError:
        return False
    current = int(time.time()) if now is None else now
    if issued > current + 30 or expiry <= current or expiry > current + SESSION_SECONDS + 30 or expiry > issued + MAX_SESSION_SECONDS:
        return False
    return hmac.compare_digest(parts[3], _signature(secret, ".".join(parts[:3])))


async def cloudflare_ui_owner(request: Request, settings: object) -> bool:
    """Verify a human Access JWT once per request; never mint a second cookie."""
    if not getattr(settings, "homelab_owner_access_sso", False) or not homelab_runtime_detected():
        return False
    assertions = request.headers.getlist("cf-access-jwt-assertion")
    if len(assertions) != 1 or not assertions[0].strip():
        return False
    if not owner_source_permitted(request.scope, settings):
        return False
    if getattr(request.state, "cloudflare_ui_owner_verified", False):
        return True
    try:
        await verify_owner_token(assertions[0].strip())
    except (OwnerConfigError, OwnerKeysUnavailable, OwnerUnauthorized):
        return False
    request.state.cloudflare_ui_owner_verified = True
    return True


def request_bearer(request: Request) -> str:
    scheme, _, value = request.headers.get("Authorization", "").partition(" ")
    return value.strip() if scheme.lower() == "bearer" else ""


async def keycloak_ui_owner(request: Request, settings: object) -> bool:
    """Bearer Keycloak owner sur les API owner ; une clé statique en Bearer échoue ici puis suit son contrôle."""
    token = request_bearer(request)
    if token.count(".") != 2 or not keycloak_owner_enabled() or not owner_source_permitted(request.scope, settings):
        return False
    try:
        await verify_keycloak_owner_token(token)
    except (OwnerConfigError, OwnerKeysUnavailable, OwnerUnauthorized):
        return False
    return True


def _login_cookie(secret: str, state: str, verifier: str, *, now: int | None = None) -> str:
    payload = f"{state}.{verifier}.{(int(time.time()) if now is None else now) + KEYCLOAK_LOGIN_SECONDS}"
    return payload + "." + _signature(secret, "keycloak-login:" + payload)


def _login_cookie_values(token: str | None, secret: str, *, now: int | None = None) -> tuple[str, str] | None:
    parts = (token or "").split(".")
    if len(parts) != 4 or not _URLSAFE.fullmatch(parts[0]) or not _URLSAFE.fullmatch(parts[1]) or not _TOKEN_SIGNATURE.fullmatch(parts[3]):
        return None
    try:
        expiry = int(parts[2])
    except ValueError:
        return None
    if expiry <= (int(time.time()) if now is None else now):
        return None
    if not hmac.compare_digest(parts[3], _signature(secret, "keycloak-login:" + ".".join(parts[:3]))):
        return None
    return parts[0], parts[1]


def _redirect_uri(request: Request) -> str | None:
    # Keycloak n'accepte que les redirect_uri déclarées du client : l'hôte n'est qu'un sélecteur.
    host = request.headers.get("host", "")
    return f"https://{host}{_CALLBACK_PATH}" if _HOST.fullmatch(host) else None


def _end_session_url(request: Request) -> str | None:
    """Déconnexion OIDC Keycloak (H16) : retour à la page owner du même hôte, URI déclarée du client."""
    host = request.headers.get("host", "")
    if not keycloak_owner_enabled() or not _HOST.fullmatch(host):
        return None
    issuer, _clients, _subjects = keycloak_owner_settings()
    query = urlencode({"client_id": BROWSER_CLIENT_ID, "post_logout_redirect_uri": f"https://{host}/api"})
    return f"{issuer}/protocol/openid-connect/logout?{query}"


def navigation_auth(request: Request, settings: object) -> NavigationAuth:
    """Presentation hints only. Every authentication route still checks its own guards."""
    permitted = bool(_secret(settings)) and owner_source_permitted(request.scope, settings)
    keycloak = permitted and keycloak_owner_enabled() and _redirect_uri(request) is not None
    return NavigationAuth(
        keycloak_available=keycloak,
        fallback_available=permitted,
        end_session_url=(_end_session_url(request) or "") if keycloak else "",
    )


def owner_ui_authenticated(request: Request, settings: object) -> bool:
    if getattr(request.state, "cloudflare_ui_owner_verified", False):
        return True
    return owner_source_permitted(request.scope, settings) and owner_cookie_valid(
        request.cookies.get(COOKIE_NAME),
        settings,
    )


def owner_cookie_write_allowed(request: Request) -> bool:
    """Forbid cross-site state changes with cookie authentication."""
    origin = request.headers.get("origin", "")
    host = request.headers.get("host", "")
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and parsed.netloc == host
        and not parsed.username
        and not parsed.password
        and parsed.path in ("", "/")
        and not parsed.query
        and not parsed.fragment
        and request.headers.get("sec-fetch-site", "same-origin") == "same-origin"
    )


def _session_login_secret(request: Request, settings: object) -> Response | str:
    """Secret de signature si POST /api/ui/session est autorisé, sinon refus : configuration, origine, réseau, clé."""
    secret = _secret(settings)
    if not secret:
        return JSONResponse(
            {"detail": "Operator authentication not configured", "code": "unconfigured"},
            status_code=503,
            headers=_DENY_HEADERS,
        )
    if not owner_cookie_write_allowed(request):
        return JSONResponse(
            {"detail": "Same-origin request required", "code": "origin_unverified"},
            status_code=403,
            headers=_DENY_HEADERS,
        )
    if not owner_source_permitted(request.scope, settings):
        # Never disclose source addresses, proxy hops or CIDR values.
        # Verify the trusted source BEFORE evaluating any submitted key
        # to keep the login oracle unavailable to untrusted networks.
        return JSONResponse(
            {"detail": "Owner network not authorized", "code": "source_unverified"},
            status_code=403,
            headers=_DENY_HEADERS,
        )
    supplied = request.headers.get("X-Diagnostics-Key", "")
    if not supplied or not secrets_match(supplied, secret):
        return JSONResponse(
            {"detail": "Unauthorized"},
            status_code=401,
            headers=_DENY_HEADERS,
        )
    return secret


def renewed_owner_cookie(token: str | None, settings: object, *, now: int | None = None) -> str | None:
    """Cookie réémis à mi-vie pour une session active ; None s'il n'y a rien à renouveler."""
    current = int(time.time()) if now is None else now
    secret = _secret(settings)
    if not secret or not token or not owner_cookie_valid(token, settings, now=current):
        return None
    issued, expiry = (int(part) for part in token.split(".")[:2])
    if expiry - current > SESSION_SECONDS // 2 or expiry >= issued + MAX_SESSION_SECONDS:
        return None
    return create_owner_cookie(secret, now=current, issued=issued)


def _renew_owner_cookie(request: Request, response: Response, settings: object, *, authenticated: bool) -> None:
    """Même attributs que la connexion ; la page relit ce statut à chaque rafraîchissement."""
    renewed = renewed_owner_cookie(request.cookies.get(COOKIE_NAME), settings) if authenticated else None
    if renewed is not None:
        response.set_cookie(COOKIE_NAME, renewed, max_age=SESSION_SECONDS, secure=True, httponly=True, samesite="strict", path="/")


def register_owner_ui_session_routes(app: FastAPI) -> None:
    """Exchange the owner key for a narrow, expiring HttpOnly browser session."""

    @app.get("/api/ui/session", include_in_schema=False)
    async def session_status(request: Request) -> JSONResponse:
        settings = get_settings()
        cloudflare = await cloudflare_ui_owner(request, settings)
        authenticated = owner_ui_authenticated(request, settings)
        payload: dict[str, bool | str] = {"authenticated": authenticated}
        if cloudflare:
            payload["provider"] = "cloudflare_access"
        if public_diagnostics_readonly_enabled():
            payload["readOnlyDiagnostics"] = True
        response = JSONResponse(payload, headers=_DENY_HEADERS)
        _renew_owner_cookie(request, response, settings, authenticated=authenticated)
        return response

    @app.post("/api/ui/session", include_in_schema=False)
    async def session_login(request: Request) -> Response:
        secret = _session_login_secret(request, get_settings())
        if isinstance(secret, Response):
            return secret
        response = JSONResponse({"authenticated": True}, headers=_DENY_HEADERS)
        response.set_cookie(
            COOKIE_NAME,
            create_owner_cookie(secret),
            max_age=SESSION_SECONDS,
            secure=True,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    @app.post("/api/ui/session/logout", include_in_schema=False)
    async def session_logout(request: Request) -> JSONResponse:
        if not owner_cookie_write_allowed(request):
            return JSONResponse(
                {"detail": "Same-origin request required"},
                status_code=403,
                headers=_DENY_HEADERS,
            )
        cloudflare = await cloudflare_ui_owner(request, get_settings())
        payload: dict[str, object] = {"authenticated": False}
        if cloudflare:
            payload["provider"] = "cloudflare_access"
        else:
            # Sans fin de session Keycloak, la reconnexion reprendrait le même compte (H16).
            end_session = _end_session_url(request)
            if end_session:
                payload["end_session"] = end_session
        response = JSONResponse(payload, headers=_DENY_HEADERS)
        response.delete_cookie(
            COOKIE_NAME,
            secure=True,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    register_keycloak_owner_login_routes(app)


def _keycloak_login_context(request: Request, settings: object) -> Response | tuple[str, str]:
    """(secret, redirect_uri), ou refus commun au login et au callback : configuration puis réseau owner."""
    secret, redirect_uri = _secret(settings), _redirect_uri(request)
    if not secret or not keycloak_owner_enabled() or redirect_uri is None:
        return JSONResponse({"detail": "Keycloak owner login not configured", "code": "unconfigured"}, status_code=503, headers=_DENY_HEADERS)
    if not owner_source_permitted(request.scope, settings):
        return JSONResponse({"detail": "Owner network not authorized", "code": "source_unverified"}, status_code=403, headers=_DENY_HEADERS)
    return secret, redirect_uri


async def _exchange_code(issuer: str, code: str, redirect_uri: str, verifier: str) -> str:
    """Échange le code PKCE ; lève httpx.HTTPError/ValueError si Keycloak est indisponible."""
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "client_id": BROWSER_CLIENT_ID,
        "code_verifier": verifier,
    }
    async with httpx.AsyncClient(timeout=5, follow_redirects=False, trust_env=False) as client:
        reply = await client.post(f"{issuer}/protocol/openid-connect/token", data=form)
    token = reply.json().get("access_token", "") if reply.status_code == 200 else ""
    return token if isinstance(token, str) else ""


def register_keycloak_owner_login_routes(app: FastAPI) -> None:
    """Connexion owner Keycloak (Authorization Code + PKCE) vers le cookie owner existant."""

    @app.get("/api/ui/session/keycloak/login", include_in_schema=False)
    async def keycloak_login(request: Request) -> Response:
        context = _keycloak_login_context(request, get_settings())
        if isinstance(context, Response):
            return context
        secret, redirect_uri = context
        issuer, _clients, _subjects = keycloak_owner_settings()
        state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
        params = {
            "response_type": "code",
            "client_id": BROWSER_CLIENT_ID,
            "redirect_uri": redirect_uri,
            "scope": "openid",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if request.query_params.get("switch") == "1":
            # « Changer de compte » (H16) : Keycloak redemande le fournisseur ; l'IdP Entra
            # ajoute prompt=select_account côté Microsoft.
            params["prompt"] = "login"
        response = RedirectResponse(f"{issuer}/protocol/openid-connect/auth?{urlencode(params)}", status_code=302, headers=_DENY_HEADERS)
        # Lax : le retour depuis Keycloak est une navigation inter-sites de premier niveau.
        response.set_cookie(
            KEYCLOAK_LOGIN_COOKIE,
            _login_cookie(secret, state, verifier),
            max_age=KEYCLOAK_LOGIN_SECONDS,
            secure=True,
            httponly=True,
            samesite="lax",
            path="/",
        )
        return response

    @app.get(_CALLBACK_PATH, include_in_schema=False)
    async def keycloak_callback(request: Request) -> Response:
        context = _keycloak_login_context(request, get_settings())
        if isinstance(context, Response):
            return context
        secret, redirect_uri = context
        if request.query_params.get("error"):
            # Refus ou annulation côté Keycloak/IdP (H16) : retour à la page owner pour réessayer,
            # sans relayer le détail de l'erreur ni ouvrir de session.
            retry = RedirectResponse("/api?operator=1&ui_full=1&owner_login=retry", status_code=303, headers=_DENY_HEADERS)
            retry.delete_cookie(KEYCLOAK_LOGIN_COOKIE, secure=True, httponly=True, samesite="lax", path="/")
            return retry
        values = _login_cookie_values(request.cookies.get(KEYCLOAK_LOGIN_COOKIE), secret)
        code = request.query_params.get("code", "")
        if values is None or not code or len(code) > 4096 or not secrets_match(request.query_params.get("state", ""), values[0]):
            return JSONResponse({"detail": "Unauthorized"}, status_code=401, headers=_DENY_HEADERS)
        issuer, _clients, _subjects = keycloak_owner_settings()
        try:
            access_token = await _exchange_code(issuer, code, redirect_uri, values[1])
            await verify_keycloak_owner_token(access_token)
        except (httpx.HTTPError, ValueError, AttributeError, OwnerConfigError, OwnerKeysUnavailable):
            return JSONResponse({"detail": "Owner identity provider unavailable"}, status_code=503, headers=_DENY_HEADERS)
        except OwnerUnauthorized:
            return JSONResponse({"detail": "Unauthorized"}, status_code=401, headers=_DENY_HEADERS)
        # Le jeton Keycloak n'est jamais stocké : il ouvre la même session HttpOnly courte que la clé owner.
        response = RedirectResponse("/api?operator=1&ui_full=1", status_code=303, headers=_DENY_HEADERS)
        response.set_cookie(COOKIE_NAME, create_owner_cookie(secret), max_age=SESSION_SECONDS, secure=True, httponly=True, samesite="strict", path="/")
        response.delete_cookie(KEYCLOAK_LOGIN_COOKIE, secure=True, httponly=True, samesite="lax", path="/")
        return response
