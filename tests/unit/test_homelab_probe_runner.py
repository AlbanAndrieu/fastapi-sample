"""Contract tests for extracted homelab HTTP/TCP probe execution."""

import asyncio
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from nabla.api import homelab_health, homelab_probe_policy
from tests.unit.catalog_v2_fixture import service as v2_service


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (200, "ok"),
        (301, "ok"),
        (401, "warn"),
        (403, "warn"),
        (407, "warn"),
        (429, "warn"),
        (404, "fail"),
        (500, "fail"),
        (530, "fail"),
        (0, "fail"),
    ],
)
def test_classify_public_http_status(status: int, expected: str) -> None:
    assert homelab_health.classify_public_http_status(status) == expected


def test_internal_probes_are_disabled_by_default(monkeypatch) -> None:
    monkeypatch.delenv("HOMELAB_INTERNAL_PROBES_ENABLED", raising=False)

    assert homelab_health.internal_probes_enabled() is False


@pytest.mark.parametrize("value", ["1", "true", "TRUE", "yes", "on"])
def test_internal_probes_can_be_explicitly_enabled(monkeypatch, value: str) -> None:
    monkeypatch.setenv("HOMELAB_INTERNAL_PROBES_ENABLED", value)

    assert homelab_health.internal_probes_enabled() is True


@pytest.mark.asyncio
async def test_internal_tcp_probe_reports_reachability(monkeypatch) -> None:
    stream = Mock()
    stream.aclose = AsyncMock()
    connect_tcp = AsyncMock(return_value=stream)
    monkeypatch.setattr(
        homelab_health.homelab_probe_runner.anyio,
        "connect_tcp",
        connect_tcp,
    )
    service = v2_service("internal-service", title="Internal service", public=False, backend=("192.168.1.30", 8443))

    result = await homelab_health._probe_internal_service(
        asyncio.Semaphore(1),
        service,
    )

    connect_tcp.assert_awaited_once_with("192.168.1.30", 8443)
    stream.aclose.assert_awaited_once_with()
    assert result["reachable"] is True
    assert result["state"] == "ok"
    assert result["host"] == "192.168.1.30"
    assert result["port"] == 8443


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "state"),
    [(200, "ok"), (403, "warn"), (404, "fail"), (530, "fail")],
)
async def test_probe_preserves_real_http_status(status: int, state: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, request=request)

    service = v2_service("service", "https://service.albandrieu.com", title="Service", public=True, edge=None)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        follow_redirects=True,
    ) as client:
        result = await homelab_health._probe_public_service(
            client,
            asyncio.Semaphore(1),
            service,
        )

    assert result["reachable"] is True
    assert result["http_status"] == status
    assert result["state"] == state
    assert result["tls_trusted"] is True


@pytest.mark.asyncio
async def test_probe_retries_get_when_head_is_not_supported() -> None:
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        status = 405 if request.method == "HEAD" else 200
        return httpx.Response(status, request=request)

    service = v2_service("service", "https://service.albandrieu.com", title="Service", public=True, edge=None)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        follow_redirects=True,
    ) as client:
        result = await homelab_health._probe_public_service(
            client,
            asyncio.Semaphore(1),
            service,
        )

    assert methods == ["HEAD", "GET"]
    assert result["http_status"] == 200
    assert result["state"] == "ok"


@pytest.mark.asyncio
async def test_probe_reports_tls_failure_as_red() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("certificate verify failed", request=request)

    service = v2_service("service", "https://service.albandrieu.com", title="Service", public=True, edge=None)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        follow_redirects=True,
    ) as client:
        result = await homelab_health._probe_public_service(
            client,
            asyncio.Semaphore(1),
            service,
        )

    assert result["reachable"] is False
    assert result["http_status"] == 0
    assert result["state"] == "fail"
    assert result["tls_trusted"] is False


@pytest.mark.asyncio
async def test_probe_fanout_budget_returns_partial_results(monkeypatch) -> None:
    fast = v2_service("fast-internal", title="Fast internal", public=False, backend=("192.0.2.10", 8080))
    slow = v2_service("slow-internal", title="Slow internal", public=False, backend=("192.0.2.11", 8081))

    async def fast_probe():
        return {
            "id": fast.service_id,
            "name": fast.name,
            "host": fast.backend_host,
            "port": fast.backend_port,
            "reachable": True,
            "state": "ok",
            "latency_ms": 1,
        }

    async def slow_probe():
        await asyncio.sleep(1)
        return {
            "id": slow.service_id,
            "name": slow.name,
            "host": slow.backend_host,
            "port": slow.backend_port,
            "reachable": True,
            "state": "ok",
            "latency_ms": 1000,
        }

    monkeypatch.setattr(homelab_health, "_SERVICE_FANOUT_BUDGET_SEC", 0.01)
    results, summary = await homelab_health._collect_bounded_probe_batch(
        [
            (fast, asyncio.create_task(fast_probe())),
            (slow, asyncio.create_task(slow_probe())),
        ],
        scope="internal",
    )

    assert summary["scheduled"] == 2
    assert summary["completed"] == 1
    assert summary["timed_out"] == 1
    assert summary["budget_seconds"] == 0.01
    assert summary["per_probe_timeout_seconds"] == 5.0
    assert summary["max_concurrency"] == homelab_probe_policy.INTERNAL_PROBE_CONCURRENCY
    assert results[0]["state"] == "ok"
    assert results[1]["timed_out"] is True
    assert results[1]["error_kind"] == "deadline"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "content_type", "expected"),
    [
        (200, "application/json", "ok"),
        (200, "text/html", "unknown"),
        (401, "application/json", "expected"),
        (403, "application/json", "expected"),
        (302, "text/html", "unknown"),
        (503, "application/json", "fail"),
    ],
)
async def test_declared_api_requires_real_json_and_never_redirects(status, content_type, expected):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/v1/endpoints/statuses"
        assert "authorization" not in request.headers
        return httpx.Response(status, headers={"Content-Type": content_type, "Location": "/login"}, request=request)

    result = await homelab_health.homelab_probe_runner._probe_declared_internal_api(
        "http://gatus:8085/api/v1/endpoints/statuses",
        timeout_seconds=1,
        transport=httpx.MockTransport(handler),
    )
    assert result["api_probe_state"] == expected
    assert result["api_http_status"] == status
