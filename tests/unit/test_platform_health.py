"""Tests for optional platform API health probes."""

import httpx
import pytest

from nabla.api import external_probe_cache, platform_health


@pytest.fixture(autouse=True)
def _disable_shared_redis(monkeypatch) -> None:
    """Keep platform cache tests independent from configured Redis."""
    monkeypatch.setattr(external_probe_cache, "_redis_client", lambda: None)


def _expire_current_value(key: str) -> None:
    envelope, stored_at = external_probe_cache._l1[key]
    envelope["current"]["fetched_at"] = 0.0
    external_probe_cache._l1[key] = (envelope, stored_at)


@pytest.mark.asyncio
async def test_cloudflare_check_is_skipped_without_credentials(monkeypatch) -> None:
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)

    result = await platform_health.check_cloudflare_tunnels()

    assert result["skipped"] is True
    assert result["reachable"] is None


@pytest.mark.asyncio
async def test_cloudflare_check_keeps_api_reachable_when_one_tunnel_needs_attention(
    monkeypatch,
) -> None:
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer token"
        return httpx.Response(
            200,
            request=request,
            json={
                "success": True,
                "result": [
                    {"name": "homelab", "status": "healthy"},
                    {"name": "backup", "status": "inactive"},
                ],
            },
        )

    class FakeAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs) -> None:
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await platform_health.check_cloudflare_tunnels()

    assert result["api_reachable"] is True
    assert result["reachable"] is True
    assert result["state"] == "ok"
    assert result["degraded"] is False
    assert result["healthy_tunnels"] == 1
    assert result["inactive_tunnels"] == 1
    assert result["unhealthy_tunnels"] == 1
    assert result["inventory_attention"] is True


@pytest.mark.asyncio
async def test_cloudflare_check_warns_when_all_tunnels_are_unhealthy(monkeypatch) -> None:
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            request=request,
            json={
                "success": True,
                "result": [
                    {"name": "legacy", "status": "inactive"},
                    {"name": "broken", "status": "down"},
                ],
            },
        )

    class FakeAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs) -> None:
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await platform_health.check_cloudflare_tunnels()

    assert result["api_reachable"] is True
    assert result["reachable"] is True
    assert result["state"] == "warn"
    assert result["degraded"] is True
    assert result["healthy_tunnels"] == 0
    assert result["inactive_tunnels"] == 1
    assert result["degraded_or_down_tunnels"] == 1


@pytest.mark.asyncio
async def test_cloudflare_404_reports_account_scope_diagnostic(monkeypatch) -> None:
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "wrong-account")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "token")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404,
            request=request,
            json={
                "success": False,
                "errors": [{"code": 7003, "message": "Could not route to account"}],
            },
        )

    class FakeAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs) -> None:
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await platform_health.check_cloudflare_tunnels()

    assert result["reachable"] is None
    assert result["api_reachable"] is True
    assert result["status_confirmed"] is False
    assert result["effective_state"] == "warn"
    assert result["http_status"] == 404
    assert "CLOUDFLARE_ACCOUNT_ID" in result["error"]


@pytest.mark.asyncio
async def test_pfsense_check_is_skipped_without_credentials(monkeypatch) -> None:
    monkeypatch.delenv("PFSENSE_API_URL", raising=False)
    monkeypatch.delenv("PFSENSE_API_KEY", raising=False)
    monkeypatch.delenv("PFSENSE_POSTURE_API_URL", raising=False)
    monkeypatch.delenv("PFSENSE_POSTURE_API_KEY", raising=False)

    result = await platform_health.check_pfsense_api()

    assert result["skipped"] is True
    assert result["reachable"] is None


@pytest.mark.asyncio
async def test_pfsense_authenticated_liveness_can_be_disabled(monkeypatch) -> None:
    monkeypatch.setenv("PFSENSE_AUTHENTICATED_PROBES_ENABLED", "false")
    monkeypatch.setenv("PFSENSE_POSTURE_API_KEY", "must-not-be-used")
    monkeypatch.setenv("FASTAPI_CLOUD_APP_ID", "app")
    monkeypatch.delenv("FASTAPI_RUNTIME_MODE", raising=False)
    monkeypatch.delenv("FASTAPI_ENV", raising=False)

    class ForbiddenAsyncClient:
        def __init__(self, *_args, **_kwargs) -> None:
            raise AssertionError("disabled pfSense liveness must not create an HTTP client")

    monkeypatch.setattr(httpx, "AsyncClient", ForbiddenAsyncClient)

    result = await platform_health.check_pfsense_api()

    assert result["reachable"] is None
    assert result["transport_reachable"] is None
    assert result["api_authenticated"] is None
    assert result["authenticated_probes_enabled"] is False
    assert result["observation_mode"] == "transport_only"
    assert result["skipped"] is True
    assert result["status_confirmed"] is False
    assert result["state"] == "unknown"
    assert result["degraded"] is False
    assert result["vantage_point"] == "fastapi_cloud"
    assert result["credential_mode"] == "disabled"


@pytest.mark.asyncio
async def test_pfsense_check_rejects_plain_http_api_key_transport(monkeypatch) -> None:
    monkeypatch.setenv("PFSENSE_API_URL", "http://172.17.0.1")
    monkeypatch.setenv("PFSENSE_POSTURE_API_KEY", "key")
    monkeypatch.delenv("PFSENSE_POSTURE_API_URL", raising=False)
    monkeypatch.delenv("PFSENSE_API_KEY", raising=False)

    result = await platform_health.check_pfsense_api()

    assert result["reachable"] is False
    assert "must use HTTPS" in result["error"]


@pytest.mark.asyncio
async def test_pfsense_check_uses_posture_key_and_lightweight_version_endpoint(monkeypatch) -> None:
    monkeypatch.setenv("PFSENSE_API_URL", "https://pfsense.example")
    monkeypatch.setenv("PFSENSE_POSTURE_API_KEY", "key")
    monkeypatch.delenv("PFSENSE_POSTURE_API_URL", raising=False)
    monkeypatch.delenv("PFSENSE_API_KEY", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v2/system/version"
        assert request.headers["X-API-Key"] == "key"
        assert request.headers["User-Agent"] == "fastapi-sample-health/1.0"
        assert request.headers["Nabla-Probe-Name"] == "pfsense-liveness"
        assert request.headers["Nabla-Probe-Request-ID"]
        return httpx.Response(200, request=request, json={"code": 200, "status": "ok"})

    class FakeAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs) -> None:
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await platform_health.check_pfsense_api()

    assert result["reachable"] is True
    assert result["http_status"] == 200
    assert result["probe"] == "pfsense_rest_api_v2"
    assert result["path"] == "/api/v2/system/version"
    assert result["credential_mode"] == "dedicated_posture"
    assert "/api/v2/status/system" not in result["url"]


@pytest.mark.asyncio
async def test_pfsense_check_ignores_generic_key_when_posture_key_is_present(monkeypatch) -> None:
    monkeypatch.setenv("PFSENSE_API_URL", "https://pfsense.example")
    monkeypatch.setenv("PFSENSE_API_KEY", "narrow-snort-key")
    monkeypatch.setenv("PFSENSE_POSTURE_API_KEY", "posture-key")

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v2/system/version"
        assert request.headers["X-API-Key"] == "posture-key"
        return httpx.Response(200, request=request, json={"code": 200, "status": "ok"})

    class FakeAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs) -> None:
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await platform_health.check_pfsense_api()

    assert result["reachable"] is True
    assert result["credential_mode"] == "dedicated_posture"


@pytest.mark.asyncio
async def test_pfsense_http_502_is_classified_as_http_response_failure(
    monkeypatch,
) -> None:
    monkeypatch.setenv("PFSENSE_API_URL", "https://pfsense.example")
    monkeypatch.setenv("PFSENSE_POSTURE_API_KEY", "posture-key")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, request=request, text="Bad Gateway")

    class FakeAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs) -> None:
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await platform_health.check_pfsense_api()

    assert result["reachable"] is True
    assert result["transport_reachable"] is True
    assert result["application_ok"] is False
    assert result["application_result"] == "http_error"
    assert result["http_status"] == 502
    assert result["error_kind"] == "http_502"
    assert result["failure_stage"] == "http_response"
    assert result["attempts"] == 1
    assert result["error"] == "pfSense API returned HTTP 502"


@pytest.mark.asyncio
async def test_pfsense_read_timeout_reports_response_stage(monkeypatch) -> None:
    monkeypatch.setenv("PFSENSE_API_URL", "https://pfsense.example")
    monkeypatch.setenv("PFSENSE_POSTURE_API_KEY", "key")
    monkeypatch.delenv("PFSENSE_POSTURE_API_URL", raising=False)
    monkeypatch.delenv("PFSENSE_API_KEY", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow pfSense response", request=request)

    class FakeAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs) -> None:
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await platform_health.check_pfsense_api()

    assert result["reachable"] is False
    assert result["error_kind"] == "read_timeout"
    assert result["failure_stage"] == "response"
    assert result["path"] == "/api/v2/system/version"
    assert result["attempts"] == 1
    assert "accepted the connection" in result["error"]
    assert "within 5s" in result["error"]


def test_pfsense_liveness_probe_budget_and_backoff_are_bounded() -> None:
    assert platform_health._PFSENSE_CONNECT_TIMEOUT_SEC == 3.0
    assert platform_health._PFSENSE_READ_TIMEOUT_SEC == 5.0
    assert platform_health._PFSENSE_MAX_ATTEMPTS == 1
    assert platform_health._PFSENSE_CACHE_POLICY.success_ttl == 60.0
    assert platform_health._PFSENSE_CACHE_POLICY.failure_ttl == 120.0
    assert platform_health._PFSENSE_CACHE_POLICY.stale_ttl == 600.0


@pytest.mark.asyncio
async def test_pfsense_cache_serves_last_good_result_after_transient_failure(
    monkeypatch,
) -> None:
    await platform_health.reset_pfsense_api_cache()
    results = iter(
        [
            {
                "reachable": True,
                "transport_reachable": True,
                "state": "ok",
                "http_status": 200,
            },
            {
                "reachable": False,
                "transport_reachable": False,
                "state": "fail",
                "error": "temporary timeout",
            },
        ],
    )

    async def check():
        return next(results)

    monkeypatch.setattr(platform_health, "check_pfsense_api", check)
    first = await platform_health.get_pfsense_api_snapshot()
    _expire_current_value(platform_health._PFSENSE_CACHE_KEY)
    stale = await platform_health.get_pfsense_api_snapshot()

    assert first["reachable"] is True
    assert stale["reachable"] is True
    assert stale["stale"] is True
    assert stale["refresh_error"] == "temporary timeout"
    await platform_health.reset_pfsense_api_cache()


@pytest.mark.asyncio
async def test_pfsense_cache_keeps_disabled_policy_current_after_prior_success(
    monkeypatch,
) -> None:
    await platform_health.reset_pfsense_api_cache()
    results = iter(
        [
            {
                "reachable": True,
                "transport_reachable": True,
                "state": "ok",
                "status_confirmed": True,
                "http_status": 200,
            },
            {
                "reachable": None,
                "transport_reachable": None,
                "api_authenticated": None,
                "authenticated_probes_enabled": False,
                "observation_mode": "transport_only",
                "skipped": True,
                "status_confirmed": False,
                "state": "unknown",
                "degraded": False,
                "credential_mode": "disabled",
            },
        ],
    )

    async def check():
        return next(results)

    monkeypatch.setattr(platform_health, "check_pfsense_api", check)
    first = await platform_health.get_pfsense_api_snapshot()
    _expire_current_value(platform_health._PFSENSE_CACHE_KEY)
    disabled = await platform_health.get_pfsense_api_snapshot()

    assert first["reachable"] is True
    assert disabled["authenticated_probes_enabled"] is False
    assert disabled["observation_mode"] == "transport_only"
    assert disabled["credential_mode"] == "disabled"
    assert disabled["stale"] is False
    await platform_health.reset_pfsense_api_cache()


@pytest.mark.asyncio
async def test_pfsense_auth_rejection_preserves_transport_reachability(
    monkeypatch,
) -> None:
    monkeypatch.setenv("PFSENSE_API_URL", "https://pfsense.example")
    monkeypatch.setenv("PFSENSE_POSTURE_API_KEY", "rejected-posture-key")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, request=request, json={"code": 401})

    class FakeAsyncClient(httpx.AsyncClient):
        def __init__(self, *args, **kwargs) -> None:
            kwargs["transport"] = httpx.MockTransport(handler)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await platform_health.check_pfsense_api()

    assert result["reachable"] is True
    assert result["transport_reachable"] is True
    assert result["api_authenticated"] is False
    assert result["application_ok"] is False
    assert result["application_result"] == "authentication_rejected"
    assert result["state"] == "warn"
    assert result["failure_stage"] == "authentication"


@pytest.mark.asyncio
async def test_pfsense_cache_keeps_auth_rejection_current(monkeypatch) -> None:
    await platform_health.reset_pfsense_api_cache()

    async def check():
        return {
            "reachable": True,
            "transport_reachable": True,
            "api_authenticated": False,
            "application_ok": False,
            "application_result": "authentication_rejected",
            "state": "warn",
            "http_status": 401,
        }

    monkeypatch.setattr(platform_health, "check_pfsense_api", check)
    result = await platform_health.get_pfsense_api_snapshot()

    assert result["http_status"] == 401
    assert result["state"] == "warn"
    assert result["stale"] is False
    await platform_health.reset_pfsense_api_cache()


@pytest.fixture(autouse=True)
def _legacy_pfsense_edge(monkeypatch):
    # Ces tests couvrent le chemin pfSense historique ; la Freebox est désormais le défaut.
    monkeypatch.setenv("NETWORK_EDGE_PROVIDER", "pfsense")
