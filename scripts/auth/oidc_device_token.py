"""Get an OIDC access token with the device authorization grant (RFC 8628).

Works with Keycloak (default: KEYCLOAK_SERVER_URL + KEYCLOAK_REALM) and with
Microsoft Entra ID (--issuer https://login.microsoftonline.com/<tenant>/v2.0).
No password ever reaches this script or fastapi-sample: the user signs in in a
browser, MFA included. See docs/adr-0001-workstation-identity-broker.md.

Usage:
    python3 scripts/auth/oidc_device_token.py --client-id fastapi-sample-cli
    python3 scripts/auth/oidc_device_token.py --client-id fastapi-sample-cli \
        --call http://127.0.0.1:8000/keycloak/protected
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

LOOPBACK = {"127.0.0.1", "::1", "localhost"}
TIMEOUT = 10


class NoRedirect(HTTPRedirectHandler):
    """A bearer token or device code is never forwarded across a redirect."""

    def redirect_request(self, *args, **kwargs):
        return None


OPENER = build_opener(NoRedirect)
# Le bot management Cloudflare devant Keycloak renvoie 403 au User-Agent par défaut
# « Python-urllib » : on s'identifie explicitement.
OPENER.addheaders = [("User-Agent", "fastapi-sample-oidc-device/1")]


def check_url(url: str, *, loopback_only: bool = False) -> str:
    """HTTPS everywhere, plain HTTP only on loopback (local Keycloak / uvicorn)."""
    parts = urlsplit(url)
    local = parts.hostname in LOOPBACK
    if loopback_only and not local:
        raise ValueError(f"refusing to send a token to non-loopback host: {parts.hostname}")
    if parts.scheme != "https" and not (parts.scheme == "http" and local):
        raise ValueError(f"insecure URL (https required outside loopback): {url}")
    return url


def same_origin(endpoint: str, issuer: str) -> str:
    """Discovery may not redirect the device code or the token to another origin."""
    a, b = urlsplit(endpoint), urlsplit(issuer)
    if (a.scheme, a.netloc) != (b.scheme, b.netloc):
        raise ValueError(f"endpoint {endpoint} is not on the issuer origin")
    return check_url(endpoint)


def _post(url: str, form: dict[str, str]) -> tuple[int, dict]:
    req = Request(url, data=urlencode(form).encode(), method="POST")  # noqa: S310 - url passed same_origin()
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with OPENER.open(req, timeout=TIMEOUT) as resp:
            return resp.status, json.load(resp)
    except HTTPError as err:  # OAuth errors come back as 400 with a JSON body
        return err.code, json.load(err)


def discover(issuer: str) -> tuple[str, str]:
    issuer = check_url(issuer.rstrip("/"))
    with OPENER.open(f"{issuer}/.well-known/openid-configuration", timeout=TIMEOUT) as resp:
        meta = json.load(resp)
    if "device_authorization_endpoint" not in meta:
        raise ValueError("issuer does not advertise the device grant (enable it on the client)")
    return same_origin(meta["device_authorization_endpoint"], issuer), same_origin(meta["token_endpoint"], issuer)


def poll(token_url: str, client_id: str, device: dict, post=_post, sleep=time.sleep) -> dict:
    interval = int(device.get("interval", 5))
    deadline = time.monotonic() + int(device.get("expires_in", 600))
    form = {
        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        "device_code": device["device_code"],
        "client_id": client_id,
    }
    while time.monotonic() < deadline:
        sleep(interval)
        status, body = post(token_url, form)
        if status == 200 and "access_token" in body:
            return body
        error = body.get("error")
        if error == "slow_down":
            interval += 5
        elif error != "authorization_pending":
            raise RuntimeError(f"device flow failed: {error or status}")
    raise RuntimeError("device code expired before sign-in")


def call(url: str, access_token: str) -> int:
    req = Request(check_url(url, loopback_only=True))  # noqa: S310 - http(s) loopback only
    req.add_header("Authorization", f"Bearer {access_token}")
    try:
        with OPENER.open(req, timeout=TIMEOUT) as resp:
            status, body = resp.status, resp.read()
    except HTTPError as err:
        status, body = err.code, err.read()
    print(f"HTTP {status}", file=sys.stderr)
    print(body.decode(errors="replace"))
    return 0 if status < 400 else 1


def default_issuer() -> str | None:
    url, realm = os.environ.get("KEYCLOAK_SERVER_URL"), os.environ.get("KEYCLOAK_REALM")
    return f"{url.rstrip('/')}/realms/{realm}" if url and realm else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--issuer", default=os.environ.get("OIDC_ISSUER") or default_issuer())
    # A *public* client: never reuse KEYCLOAK_CLIENT_SECRET's confidential client here.
    parser.add_argument("--client-id", default=os.environ.get("OIDC_CLI_CLIENT_ID"))
    parser.add_argument("--scope", default=os.environ.get("OIDC_SCOPE", "openid profile email"))
    parser.add_argument("--call", metavar="URL", help="loopback URL to call with the token instead of printing it")
    args = parser.parse_args(argv)
    if not args.issuer or not args.client_id:
        parser.error("set --issuer (or KEYCLOAK_SERVER_URL + KEYCLOAK_REALM) and --client-id")

    device_url, token_url = discover(args.issuer)
    status, device = _post(device_url, {"client_id": args.client_id, "scope": args.scope})
    if status != 200:
        raise RuntimeError(f"device authorization refused: {device.get('error', status)}")
    print(device.get("verification_uri_complete") or device["verification_uri"], file=sys.stderr)
    print(f"code: {device['user_code']}", file=sys.stderr)

    token = poll(token_url, args.client_id, device)["access_token"]
    if args.call:
        return call(args.call, token)
    print(token)  # stdout only, for TOKEN=$(...); never written to disk
    return 0


if __name__ == "__main__":
    sys.exit(main())
