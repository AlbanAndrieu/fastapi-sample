"""Owner verifiers accept RS256 only and never open when Keycloak keys are lost (RoutePolicy P2, task 1.1)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from starlette.testclient import TestClient

from nabla import access_control, cloudflare_ops_access as owner, keycloak_owner_access as kc

CF_ISSUER = "https://fixture.cloudflareaccess.com"
KC_SERVER = "https://keycloak.fixture.test"
KC_ISSUER = f"{KC_SERVER}/realms/nabla"
AUDIENCE = "fixture-ops-audience"
SUBJECT = "fixture-owner"
KID = "fixture-kid"
OWNER_IP = "82.66.4.247"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _claims(issuer: str) -> dict[str, object]:
    """Claims both verifiers accept, so only the signature can cause a refusal."""
    now = int(time.time())
    return {
        "iss": issuer,
        "aud": [AUDIENCE],
        "sub": SUBJECT,
        "type": "app",
        "typ": "Bearer",
        "azp": "fastapi-sample",
        "iat": now - 1,
        "nbf": now - 1,
        "exp": now + 120,
    }


@pytest.fixture
def identity(monkeypatch: pytest.MonkeyPatch):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
    public.update({"kid": KID, "alg": "RS256"})

    async def keys(_issuer: str, _certs_path: str = "") -> list[dict[str, object]]:
        return [public]

    settings = SimpleNamespace(
        ops_access_issuer=CF_ISSUER,
        ops_access_aud=AUDIENCE,
        ops_access_owner_subjects=SUBJECT,
        keycloak_server_url=KC_SERVER,
        keycloak_realm="nabla",
        keycloak_owner_subjects=SUBJECT,
        keycloak_owner_clients="fastapi-sample",
        ops_route_policy_strict=False,
        homelab_trusted_cidrs=f"{OWNER_IP}/32",
    )
    for module in (owner, kc):
        monkeypatch.setattr(module, "signing_keys", keys)
    for module in (owner, kc, access_control):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    return private


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("verify", "issuer"),
    [(owner.verify_owner_token, CF_ISSUER), (kc.verify_keycloak_owner_token, KC_ISSUER)],
    ids=["cloudflare", "keycloak"],
)
async def test_only_rs256_signatures_are_accepted(identity, verify, issuer) -> None:
    claims = _claims(issuer)
    assert await verify(jwt.encode(claims, identity, algorithm="RS256", headers={"kid": KID})) == SUBJECT

    pem = identity.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    body = _b64(json.dumps(claims).encode())

    def with_header(alg: str, sign) -> str:
        signed = f"{_b64(json.dumps({'alg': alg, 'kid': KID}).encode())}.{body}"
        return f"{signed}.{_b64(sign(signed.encode()))}"

    def public_key_hmac(raw: bytes) -> bytes:
        return hmac.new(pem, raw, hashlib.sha256).digest()

    for forged in (
        with_header("none", lambda _raw: b""),
        with_header("HS256", public_key_hmac),  # public key reused as an HMAC secret
        with_header("RS256", public_key_hmac),
        jwt.encode(claims, identity, algorithm="RS512", headers={"kid": KID}),
    ):
        with pytest.raises(owner.OwnerUnauthorized):
            await verify(forged)


def test_keycloak_jwks_loss_is_503_never_open(identity, monkeypatch: pytest.MonkeyPatch) -> None:
    app = FastAPI()
    app.middleware("http")(access_control.operations_access_middleware)

    @app.get("/private/ops/api/v1/summary")
    def summary() -> dict[str, bool]:
        return {"ok": True}

    client = TestClient(app, client=(OWNER_IP, 53000))
    token = jwt.encode(_claims(KC_ISSUER), identity, algorithm="RS256", headers={"kid": KID})
    bearer = {"Authorization": f"Bearer {token}"}
    assert client.get("/private/ops/api/v1/summary", headers=bearer).status_code == 200

    async def unavailable(_issuer: str, _certs_path: str = ""):
        raise owner.OwnerKeysUnavailable

    monkeypatch.setattr(kc, "signing_keys", unavailable)
    assert client.get("/private/ops/api/v1/summary", headers=bearer).status_code == 503
