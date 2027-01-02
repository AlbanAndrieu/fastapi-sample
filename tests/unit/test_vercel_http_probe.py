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
@pytest.mark.parametrize("redirect_method", ["HEAD", "GET"])
async def test_vercel_bypass_never_follows_cross_origin_redirect(monkeypatch, redirect_method):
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
        if "x-vercel-protection-bypass" not in request.headers:
            return httpx.Response(429)
        if redirect_method == "GET" and request.method == "HEAD":
            return httpx.Response(405)
        return httpx.Response(302, headers={"location": "https://other.example/"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond), follow_redirects=True) as client:
        result = await runner.probe_public_service(client, asyncio.Semaphore(2), service, http_probe=runner.probe_http_endpoint, edge_probe=AsyncMock())
    assert len(calls) == (3 if redirect_method == "GET" else 2)
    assert all(call.url.host == "www.albanandrieu.com" for call in calls)
    assert calls[-1].method == redirect_method
    assert result["vercel_bypass_state"] == "unverified"
    assert result["state"] == "fail"


@pytest.mark.asyncio
@pytest.mark.parametrize("stalled_phase", ["bypass", "provider"])
async def test_vercel_optional_deadline_preserves_public_429_and_completed_axis(monkeypatch, stalled_phase):
    service = CatalogRoute(
        entity_ref="component:default/site-alban",
        service_id="site-alban",
        name="Alban",
        visibility="public",
        external_hosted=True,
        hostnames=("www.albanandrieu.com",),
    )
    monkeypatch.setenv("VERCEL_SITE_ALBAN_BYPASS_SECRET", "fake-alban-value")
    monkeypatch.setattr(runner, "_VERCEL_ENRICHMENT_BUDGET_SEC", 0.05)
    monkeypatch.setattr(runner, "cached_provider_status", lambda: None)
    cancelled = asyncio.Event()

    async def hang():
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    async def http_probe(*_args, **kwargs):
        if kwargs.get("automation_secret"):
            if stalled_phase == "bypass":
                await hang()
            return {"http_status": 200, "state": "ok", "tls_trusted": True}
        return {"http_status": 429, "state": "warn", "tls_trusted": True, "dns_state": "ok", "probe_timing": {}}

    async def status(_client):
        if stalled_phase == "provider":
            await hang()
        return {"indicator": "major", "observed_at": "2027-01-02T00:00:00+00:00"}

    monkeypatch.setattr(runner, "provider_status", status)
    edge = AsyncMock()
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _request: httpx.Response(500)), trust_env=False) as client:
        result = await asyncio.wait_for(
            runner.probe_public_service(client, asyncio.Semaphore(2), service, http_probe=http_probe, edge_probe=edge),
            timeout=1,
        )
    assert cancelled.is_set()
    assert result["http_status"] == result["anonymous_http_status"] == 429
    assert result["state"] == "fail"
    assert result["error_kind"] == "rate_limited"
    assert isinstance(result["probe_timing"]["access_secondary_ms"], int)
    if stalled_phase == "bypass":
        assert result["vercel_bypass_state"] == "unverified"
        assert result["provider_status"]["indicator"] == "major"
    else:
        assert result["vercel_bypass_state"] == "pass"
        assert result["authenticated_http_status"] == 200
        assert result["provider_status"]["indicator"] == "unknown"
    edge.assert_not_awaited()


@pytest.mark.asyncio
async def test_vercel_no_remaining_enrichment_budget_keeps_public_failure(monkeypatch):
    service = CatalogRoute(
        entity_ref="component:default/site-alban",
        service_id="site-alban",
        name="Alban",
        visibility="public",
        external_hosted=True,
        hostnames=("www.albanandrieu.com",),
    )
    monkeypatch.setattr(runner, "_VERCEL_ENRICHMENT_BUDGET_SEC", 0)
    monkeypatch.setattr(runner, "cached_provider_status", lambda: {"indicator": "minor", "observed_at": "2027-01-02T00:00:00+00:00"})
    provider = AsyncMock()
    monkeypatch.setattr(runner, "provider_status", provider)
    http = AsyncMock(return_value={"http_status": 429, "state": "warn", "dns_state": "ok"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _request: httpx.Response(500)), trust_env=False) as client:
        result = await runner.probe_public_service(client, asyncio.Semaphore(1), service, http_probe=http, edge_probe=AsyncMock())
    assert result["state"] == "fail"
    assert result["http_status"] == 429
    assert result["vercel_bypass_state"] == "not_run"
    assert result["provider_status"]["indicator"] == "minor"
    http.assert_awaited_once()
    provider.assert_not_awaited()
