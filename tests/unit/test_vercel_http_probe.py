"""Real HTTP transport regression: the bypass is scoped and never hides public 429."""

import asyncio
from unittest.mock import AsyncMock

import httpx
import pytest

from nabla.api import homelab_probe_runner as runner
from nabla.api.catalog_routes import CatalogRoute


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("site", "hostname", "variable"),
    [
        ("site-alban", "www.albanandrieu.com", "VERCEL_SITE_ALBAN_BYPASS_SECRET"),
        ("site-bababou", "www.bababou.com", "VERCEL_SITE_BABABOU_BYPASS_SECRET"),
    ],
)
async def test_vercel_429_bypass_remains_separate(monkeypatch, site, hostname, variable):
    service = CatalogRoute(entity_ref=f"component:default/{site}", service_id=site, name=site, visibility="public", external_hosted=True, hostnames=(hostname,))
    monkeypatch.setenv(variable, "fake-automation-bypass")
    monkeypatch.setattr(runner, "probe_dns_hostname", AsyncMock(return_value={"dns_state": "ok", "dns_resolved": ["1.1.1.1"]}))
    monkeypatch.setattr(runner, "provider_status", AsyncMock(return_value={"indicator": "none"}))
    calls = []

    def respond(request):
        calls.append(request)
        if request.headers.get("x-vercel-protection-bypass") == "fake-automation-bypass":
            return httpx.Response(200)
        return httpx.Response(429)

    edge = AsyncMock()
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond), follow_redirects=True) as client:
        result = await runner.probe_public_service(client, asyncio.Semaphore(2), service, http_probe=runner.probe_http_endpoint, edge_probe=edge)
    assert result["http_status"] == 429
    assert result["state"] == "fail"
    assert result["authenticated_http_status"] == 200
    assert result["vercel_bypass_state"] == "pass"
    assert result["origin_reached"] is True
    assert len(calls) == 2
    assert "x-vercel-protection-bypass" not in calls[0].headers
    assert calls[1].url.host == hostname
    assert "fake-automation-bypass" not in str(result)
    edge.assert_not_awaited()


@pytest.mark.asyncio
async def test_vercel_bypass_never_follows_cross_origin_redirect(monkeypatch):
    service = CatalogRoute(
        entity_ref="component:default/site-alban",
        service_id="site-alban",
        name="Alban",
        visibility="public",
        external_hosted=True,
        hostnames=("www.albanandrieu.com",),
    )
    monkeypatch.setenv("VERCEL_SITE_ALBAN_BYPASS_SECRET", "fake-automation-bypass")
    monkeypatch.setattr(runner, "probe_dns_hostname", AsyncMock(return_value={"dns_state": "ok", "dns_resolved": ["1.1.1.1"]}))
    monkeypatch.setattr(runner, "provider_status", AsyncMock(return_value={"indicator": "unknown"}))
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(302, headers={"location": "https://other.example/"}) if "x-vercel-protection-bypass" in request.headers else httpx.Response(429)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond), follow_redirects=True) as client:
        result = await runner.probe_public_service(client, asyncio.Semaphore(2), service, http_probe=runner.probe_http_endpoint, edge_probe=AsyncMock())
    assert len(calls) == 2
    assert result["vercel_bypass_state"] == "unverified"
    assert result["state"] == "fail"
