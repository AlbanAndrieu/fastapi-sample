#!/usr/bin/env python3
"""Recette en lecture : l'image déployée refuse les identités absentes, forgées ou non ASCII.

    python3 scripts/check-deployed-refusals.py --base-url https://fastapi-sample.fastapicloud.dev

Aucun secret n'est lu ni envoyé : seuls des identifiants factices partent. Le reçu
JSON ne contient que des codes HTTP. Code retour 1 si une route privée répond autre
chose qu'un refus (2xx, redirection, 404, 5xx hors 503 « clé absente »), 2 si la
preuve est incomplète : hôte injoignable, version illisible ou refus venu de la
bordure (Cloudflare) et non de FastAPI.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

TIMEOUT_SECONDS = 15
# L'agent urllib par défaut est bloqué en bordure Cloudflare (403 qui ne prouve rien).
USER_AGENT = "nabla-refusal-check/1.0"
# 503 : la clé de cette portée n'est pas configurée sur le runtime, la route reste fermée.
REFUSED = frozenset({401, 403, 503})
# Une route par portée de RoutePolicy, plus les routes de Strix vuln-0001 (CWE-306).
ANONYMOUS = (
    ("GET", "/api/homelab/status"),
    ("GET", "/api/homelab/versions"),
    ("GET", "/api/public-topology"),
    ("GET", "/api/site/catalog/v2"),
    ("GET", "/private/ops/api/v1/summary"),
    ("GET", "/metrics"),
    ("GET", "/mcp"),
    ("GET", "/v1/mcp/ops/servers"),
    ("GET", "/v1/runtime"),
    ("GET", "/v1/tavily/search"),
    ("GET", "/v1/searxng/search"),
    ("GET", "/v2/profile/search"),
    ("GET", "/v2/rss/triage"),
    ("GET", "/internal-cloud-api"),
    ("GET", "/external-api"),
    # Sans corps : une protection retirée donnerait 422, jamais un appel au modèle.
    ("POST", "/run"),
)
CREDENTIAL_PATHS = ("/api/homelab/status", "/private/ops/api/v1/summary", "/v2/rss/triage")
KEY_HEADERS = ("X-Diagnostics-Key", "X-Admin-Key", "X-MCP-Key", "X-Metrics-Key")


def _b64(value: dict[str, object]) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()


def forged_tokens() -> dict[str, str]:
    """JWT factices : aucune signature valide, aucun sujet réel."""
    now = int(time.time())
    claims = _b64({"iss": "https://issuer.invalid", "sub": "refusal-probe", "typ": "Bearer", "azp": "fastapi-sample", "iat": now, "exp": now + 60})
    return {
        "jwt-alg-none": f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{claims}.",
        "jwt-hs256": f"{_b64({'alg': 'HS256', 'kid': 'probe', 'typ': 'JWT'})}.{claims}.{'A' * 43}",
        "jwt-rs256-unknown-kid": f"{_b64({'alg': 'RS256', 'kid': 'probe', 'typ': 'JWT'})}.{claims}.{'A' * 342}",
        "non-ascii": "clé",
    }


def cases() -> list[tuple[str, str, str, dict[str, str]]]:
    rows: list[tuple[str, str, str, dict[str, str]]] = [("anonymous", method, path, {}) for method, path in ANONYMOUS]
    for path in CREDENTIAL_PATHS:
        for name, token in forged_tokens().items():
            rows.append((name, "GET", path, {"Authorization": f"Bearer {token}"}))
        rows.append(("access-jwt-forged", "GET", path, {"Cf-Access-Jwt-Assertion": forged_tokens()["jwt-hs256"]}))
        rows.extend((f"non-ascii {header}", "GET", path, {header: "clé"}) for header in KEY_HEADERS)
    return rows


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:
        """Une redirection n'est pas un refus : la rendre telle quelle."""


_OPENER = build_opener(_NoRedirect)


def request(method: str, url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    """Renvoie (code, corps borné) ; code 0 si l'hôte est injoignable."""
    # http.client encode les en-têtes en latin-1 : passer les octets UTF-8 tels quels.
    raw = {name: value.encode("utf-8").decode("latin-1") for name, value in {"User-Agent": USER_AGENT, **headers}.items()}
    try:
        with _OPENER.open(Request(url, method=method, headers=raw), timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 # nosec B310
            return response.status, response.read(65536)
    except HTTPError as error:
        return error.code, error.read(65536)
    except (URLError, TimeoutError, ConnectionError):
        return 0, b""


def _application_refusal(body: bytes) -> bool:
    """Vrai si le corps est le refus JSON de FastAPI, pas une page de la bordure."""
    try:
        payload = json.loads(body)
    except ValueError:
        return False
    return isinstance(payload, dict) and "detail" in payload


def outcome_for(status: int, body: bytes) -> str:
    if status == 0:
        return "NOT_RUN"
    if status not in REFUSED:
        return "FAIL"
    return "PASS" if _application_refusal(body) else "NOT_RUN"


def release(base_url: str) -> dict[str, object]:
    status, body = request("GET", f"{base_url}/v2/version", {})
    if status != 200:
        return {}
    try:
        payload = json.loads(body)
    except ValueError:
        return {}
    return {key: payload.get(key) for key in ("release_version", "build_revision", "deployment_id")}


def receipt(base_url: str) -> dict[str, object]:
    results = []
    for case, method, path, headers in cases():
        status, body = request(method, base_url + path, headers)
        results.append({"case": case, "method": method, "path": path, "status": status, "outcome": outcome_for(status, body)})
    outcomes = {row["outcome"] for row in results}
    version = release(base_url)
    # Sans version lue, le reçu ne prouve rien sur une image précise.
    verdict = "FAIL" if "FAIL" in outcomes else "NOT_RUN" if "NOT_RUN" in outcomes or not version else "PASS"
    return {
        "schema_version": 1,
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "base_url": base_url,
        "deployed": version,
        "verdict": verdict,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", required=True)
    base_url = parser.parse_args(argv).base_url.rstrip("/")
    parts = urlsplit(base_url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.path or parts.query:
        parser.error("--base-url attend une origine http(s) sans identifiant ni chemin")
    report = receipt(base_url)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["verdict"] == "PASS":
        return 0
    return 1 if report["verdict"] == "FAIL" else 2


if __name__ == "__main__":
    sys.exit(main())
