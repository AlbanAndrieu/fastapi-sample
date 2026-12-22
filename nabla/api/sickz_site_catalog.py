"""Outside-in proof that the Site catalog route refuses anonymous callers (roadmap H17).

The owner workstation sits in the Site's owner CIDR and gets 200, so the refusal can
only be observed from a vantage outside it: this Cloud runtime. One fixed URL, no
credentials, no redirect, no body kept. A Vercel bot challenge (429) masks the
application answer, so it is ``unverified``, never a pass. With
``SITE_CATALOG_PROBE_KEY`` set, the probe sends the WAF bypass header so the
application answer becomes observable; it still carries no application credential.
"""

from __future__ import annotations

from typing import Any

import httpx

from nabla.api.platform_health_diagnostics import utc_now
from nabla.config_settings import get_settings

SITE_CATALOG_URL = "https://www.albanandrieu.com/api/homelab-catalog-v2"
_TIMEOUT_SECONDS = 5.0
# Exception WAF Vercel (nabla-compose terraform/vercel-waf) : lève seulement le challenge
# anti-bot, jamais l'authentification de la route ; la valeur n'est jamais renvoyée.
PROBE_HEADER = "x-nabla-catalog-probe"


def _probe_headers() -> dict[str, str]:
    key = get_settings().site_catalog_probe_key
    value = key.get_secret_value().strip() if key is not None else ""
    return {PROBE_HEADER: value} if value else {}


def classify_site_catalog_response(status: int, headers: httpx.Headers | dict[str, str]) -> dict[str, Any]:
    """Map an anonymous response to the H17 verdict."""
    challenge = str(headers.get("x-vercel-mitigated", "")).lower() == "challenge"
    if status in (401, 403) and not challenge:
        return {"verdict": "denied", "secure": True, "http_status": status}
    if challenge or status == 429:
        return {"verdict": "unverified", "secure": None, "http_status": status, "reason": "vercel_challenge"}
    if 200 <= status < 300:
        return {"verdict": "exposed", "secure": False, "http_status": status}
    return {"verdict": "unverified", "secure": None, "http_status": status, "reason": "unexpected_status"}


async def probe_site_catalog_anonymous(client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    """Call the Site catalog route without any credential and classify the answer."""
    headers = _probe_headers()
    base = {
        "url": SITE_CATALOG_URL,
        "observed_at": utc_now(),
        "vantage": "fastapi_cloud_outside_owner_cidr",
        "challenge_bypass_header": bool(headers),
    }
    try:
        if client is not None:
            response = await client.get(SITE_CATALOG_URL, headers=headers)
        else:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(_TIMEOUT_SECONDS),
                follow_redirects=False,
                trust_env=False,
            ) as probe_client:
                response = await probe_client.get(SITE_CATALOG_URL, headers=headers)
    except httpx.HTTPError as exc:
        return {
            **base,
            "verdict": "unverified",
            "secure": None,
            "reason": "probe_error",
            "exception_type": type(exc).__name__,
        }
    return {**base, **classify_site_catalog_response(response.status_code, response.headers)}
