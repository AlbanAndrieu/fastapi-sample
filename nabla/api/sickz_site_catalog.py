"""Outside-in proof that the Site catalog route refuses anonymous callers (roadmap H17).

The owner workstation sits in the Site's owner CIDR and gets 200, so the refusal can
only be observed from a vantage outside it: this Cloud runtime. One fixed URL, no
credentials, no redirect, no body kept. A Vercel bot challenge (429) masks the
application answer, so it is ``unverified``, never a pass.
"""

from __future__ import annotations

from typing import Any

import httpx

from nabla.api.platform_health_diagnostics import utc_now

SITE_CATALOG_URL = "https://www.albanandrieu.com/api/homelab-catalog-v2"
_TIMEOUT_SECONDS = 5.0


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
    base = {"url": SITE_CATALOG_URL, "observed_at": utc_now(), "vantage": "fastapi_cloud_outside_owner_cidr"}
    try:
        if client is not None:
            response = await client.get(SITE_CATALOG_URL)
        else:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(_TIMEOUT_SECONDS),
                follow_redirects=False,
                trust_env=False,
            ) as probe_client:
                response = await probe_client.get(SITE_CATALOG_URL)
    except httpx.HTTPError as exc:
        return {
            **base,
            "verdict": "unverified",
            "secure": None,
            "reason": "probe_error",
            "exception_type": type(exc).__name__,
        }
    return {**base, **classify_site_catalog_response(response.status_code, response.headers)}
