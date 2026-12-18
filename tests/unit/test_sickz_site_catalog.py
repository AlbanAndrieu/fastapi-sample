"""H17 : verdict du refus anonyme du catalogue Site, hors ligne (transport simulé)."""

from __future__ import annotations

import httpx
import pytest

from nabla.api.sickz_site_catalog import SITE_CATALOG_URL, probe_site_catalog_anonymous


def _client(status: int, headers: dict[str, str] | None = None, seen: list | None = None) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, headers=headers or {}, text='{"secret":"never kept"}')

    return httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "headers", "verdict", "secure"),
    [
        (401, {}, "denied", True),
        (403, {}, "denied", True),
        (429, {"x-vercel-mitigated": "challenge"}, "unverified", None),
        (403, {"x-vercel-mitigated": "challenge"}, "unverified", None),
        (200, {}, "exposed", False),
        (502, {}, "unverified", None),
    ],
)
async def test_verdicts(status, headers, verdict, secure):
    async with _client(status, headers) as client:
        result = await probe_site_catalog_anonymous(client)
    assert result["verdict"] == verdict
    assert result["secure"] is secure
    assert "secret" not in str(result)


@pytest.mark.asyncio
async def test_request_is_anonymous_and_fixed():
    seen: list[httpx.Request] = []
    async with _client(401, seen=seen) as client:
        await probe_site_catalog_anonymous(client)
    assert str(seen[0].url) == SITE_CATALOG_URL
    assert not {"authorization", "cookie", "x-api-key"} & {k.lower() for k in seen[0].headers}


@pytest.mark.asyncio
async def test_network_error_is_unverified_not_down():
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(boom)) as client:
        result = await probe_site_catalog_anonymous(client)
    assert result["verdict"] == "unverified" and result["reason"] == "probe_error"
