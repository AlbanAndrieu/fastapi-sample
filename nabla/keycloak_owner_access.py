"""Identité owner Keycloak : JWT d'accès du realm validés localement par JWKS.

Complète Cloudflare Access sans le remplacer : mêmes exceptions, même réseau
owner, aucun appel `userinfo` par requête (ADR 0001).
"""

from __future__ import annotations

import re
from typing import Any

import jwt

from nabla.cloudflare_ops_access import OwnerConfigError, OwnerUnauthorized, signing_keys
from nabla.config_settings import get_settings

CERTS_PATH = "/protocol/openid-connect/certs"
# Client public du realm pour la connexion navigateur (Authorization Code + PKCE).
BROWSER_CLIENT_ID = "fastapi-sample"
_REALM = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _csv(value: str | None) -> frozenset[str]:
    return frozenset(v.strip() for v in (value or "").split(",") if v.strip())


def _realm_settings() -> tuple[str, frozenset[str]]:
    """Renvoie (issuer, clients autorisés) ou lève OwnerConfigError."""
    cfg = get_settings()
    server = (cfg.keycloak_server_url or "").rstrip("/")
    realm = cfg.keycloak_realm or ""
    clients = _csv(cfg.keycloak_owner_clients)
    if not server.startswith("https://") or not _REALM.fullmatch(realm) or not clients:
        raise OwnerConfigError
    return f"{server}/realms/{realm}", clients


def keycloak_owner_settings() -> tuple[str, frozenset[str], frozenset[str]]:
    """Renvoie (issuer, clients autorisés, sujets owner) ou lève OwnerConfigError."""
    issuer, clients = _realm_settings()
    subjects = _csv(get_settings().keycloak_owner_subjects)
    if not subjects:
        raise OwnerConfigError
    return issuer, clients, subjects


def keycloak_owner_enabled() -> bool:
    try:
        keycloak_owner_settings()
    except OwnerConfigError:
        return False
    return True


async def _verified_claims(token: str, issuer: str, clients: frozenset[str]) -> tuple[str, dict[str, Any]]:
    """Renvoie (sujet, claims) après contrôle de signature, issuer, durée, type et client."""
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
    if decoded.get("typ") != "Bearer" or decoded.get("azp") not in clients or not isinstance(subject, str) or not subject:
        raise OwnerUnauthorized
    return subject, decoded


async def verify_keycloak_owner_token(token: str) -> str:
    """Renvoie le sujet owner ; refuse ID token, refresh token et clients inconnus."""
    issuer, clients, subjects = keycloak_owner_settings()
    subject, _claims = await _verified_claims(token, issuer, clients)
    if subject not in subjects:
        raise OwnerUnauthorized
    return subject


async def verify_keycloak_role_token(token: str, role: str) -> str:
    """Renvoie le sujet d'un jeton portant ce rôle de realm ; n'accorde aucun droit owner."""
    issuer, clients = _realm_settings()
    subject, claims = await _verified_claims(token, issuer, clients)
    access = claims.get("realm_access")
    roles = access.get("roles") if isinstance(access, dict) else None
    if not isinstance(roles, list) or role not in roles:
        raise OwnerUnauthorized
    return subject
