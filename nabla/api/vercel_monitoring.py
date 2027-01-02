"""Fixed Vercel project identities, dedicated probe credentials and public status."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
import json
import os
import re
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import httpx

if TYPE_CHECKING:
    from nabla.api.catalog_routes import CatalogRoute

STATUS_URL = "https://www.vercel-status.com/api/v2/status.json"
STATUS_PAGE = "https://www.vercel-status.com/"
_STATUS_TTL = 300
_STATUS_MAX_BYTES = 16_384
_STATUS_INDICATORS = frozenset({"none", "minor", "major", "critical", "maintenance"})
# Each project has its own automation secret, never a Cloudflare credential or
# Vercel API token. Match canonical catalogue identity AND exact HTTPS origin.
_PROJECTS = {
    "site-alban": ("www.albanandrieu.com", "VERCEL_SITE_ALBAN_BYPASS_SECRET"),
    "site-bababou": ("www.bababou.com", "VERCEL_SITE_BABABOU_BYPASS_SECRET"),
}
_status_lock = asyncio.Lock()
_status_cache: tuple[float, dict[str, Any]] | None = None


def vercel_project(service: CatalogRoute) -> str | None:
    project = _PROJECTS.get(service.service_id)
    if project is None or not service.external_hosted or service.entity_ref != f"component:default/{service.service_id}" or service.access_required:
        return None
    target = service.public_https_probe_url
    if not target:
        return None
    url = urlsplit(target)
    if url.scheme != "https" or url.netloc != project[0] or url.query or url.fragment:
        return None
    return service.service_id


def bypass_secret(project: str) -> str | None:
    item = _PROJECTS.get(project)
    if item is None:
        return None
    value = os.getenv(item[1], "").strip()
    if not value or len(value) > 1024 or not value.isascii() or not value.isprintable() or re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", value):
        return None
    return value


async def _read_status(client: httpx.AsyncClient) -> str:
    """Bound the public provider response; do not retain descriptions or headers."""
    try:
        async with asyncio.timeout(2), client.stream("GET", STATUS_URL, headers={"Accept": "application/json"}, follow_redirects=False) as response:
            if response.status_code != 200:
                return "unknown"
            payload = bytearray()
            async for chunk in response.aiter_bytes():
                if len(payload) + len(chunk) > _STATUS_MAX_BYTES:
                    return "unknown"
                payload.extend(chunk)
            data = json.loads(payload)
            indicator = data.get("status", {}).get("indicator") if isinstance(data, dict) and isinstance(data.get("status"), dict) else None
            return indicator if isinstance(indicator, str) and indicator in _STATUS_INDICATORS else "unknown"
    except (TimeoutError, httpx.HTTPError, OSError, ValueError, TypeError):
        return "unknown"


def cached_provider_status() -> dict[str, Any] | None:
    """Return a fresh cached result without acquiring a lock or performing I/O."""
    if _status_cache is not None and time.monotonic() - _status_cache[0] < _STATUS_TTL:
        return dict(_status_cache[1])
    return None


async def provider_status(client: httpx.AsyncClient) -> dict[str, Any]:
    """One bounded Statuspage read per five minutes per runtime, shared by both sites."""
    global _status_cache  # noqa: PLW0603 -- single-flight process cache
    async with _status_lock:
        cached = cached_provider_status()
        if cached is not None:
            return cached
        indicator = await _read_status(client)
        sample = {"indicator": indicator, "observed_at": datetime.now(UTC).isoformat()}
        _status_cache = (time.monotonic(), sample)
        return dict(sample)
