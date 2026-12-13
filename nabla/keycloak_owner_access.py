"""Identité owner Keycloak : JWT d'accès du realm validés localement par JWKS.

Complète Cloudflare Access sans le remplacer : mêmes exceptions, même réseau
owner, aucun appel `userinfo` par requête (ADR 0001).
"""

from __future__ import annotations

import re

import jwt

from nabla.cloudflare_ops_access import OwnerConfigError, OwnerUnauthorized, signing_keys
from nabla.config_settings import get_settings

CERTS_PATH = "/protocol/openid-connect/certs"
# Client public du realm pour la connexion navigateur (Authorization Code + PKCE).
BROWSER_CLIENT_ID = "fastapi-sample-owner"
_REALM = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _csv(value: str | None) -> frozenset[str]:
    return frozenset(v.strip() for v in (value or "").split(",") if v.strip())


def keycloak_owner_settings() -> tuple[str, frozenset[str], frozenset[str]]:
    """Renvoie (issuer, clients autorisés, sujets owner) ou lève OwnerConfigError."""
    cfg = get_settings()
    server = (cfg.keycloak_server_url or "").rstrip("/")
    realm = cfg.keycloak_realm or ""
    subjects = _csv(cfg.keycloak_owner_subjects)
    clients = _csv(cfg.keycloak_owner_clients)
    if not server.startswith("https://") or not _REALM.fullmatch(realm) or not subjects or not clients:
        raise OwnerConfigError
    return f"{server}/realms/{realm}", clients, subjects


def keycloak_owner_enabled() -> bool:
    try:
        keycloak_owner_settings()
    except OwnerConfigError:
        return False
    return True


async def verify_keycloak_owner_token(token: str) -> str:
    """Renvoie le sujet owner ; refuse ID token, refresh token et clients inconnus."""
    issuer, clients, subjects = keycloak_owner_settings()
    if not token or len(token) > 8192:
        raise OwnerUnauthorized
    try:
        header = jwt.get_unverified_header(token)
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise OwnerUnauthorized from exc
    if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str) or not header["kid"]:
        raise OwnerUnauthorized
    key = next((k for k in await signing_keys(issuer, CERTS_PATH) if k["kid"] == header["kid"]), None)
    if key is None:
        raise OwnerUnauthorized
    try:
        decoded = jwt.decode(
            token,
            jwt.PyJWK.from_dict(key, algorithm="RS256").key,
            algorithms=["RS256"],
            issuer=issuer,
            leeway=30,
            # Les jetons d'accès Keycloak portent `aud: account` sans mapper dédié :
            # le client émetteur est vérifié par `azp` ci-dessous.
            options={"require": ["iss", "iat", "exp", "sub"], "verify_aud": False},
        )
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise OwnerUnauthorized from exc
    subject = decoded.get("sub")
    if decoded.get("typ") != "Bearer" or decoded.get("azp") not in clients or not isinstance(subject, str) or subject not in subjects:
        raise OwnerUnauthorized
    return subject
