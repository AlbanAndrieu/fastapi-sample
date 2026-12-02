"""Regression tests for health-board request-scoped provider reuse."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from nabla.api import catalog_routes, health_board, health_checks, homelab_health, homelab_health_evidence, observability_health, platform_health
from nabla.api.cloudflare_exposure_observer import CloudflareExposureSnapshot
from nabla.api.cloudflare_tunnels import CloudflareTunnelObservation


def _request():
    return SimpleNamespace(
        app=SimpleNamespace(version="test"),
        url=SimpleNamespace(hostname="localhost"),
    )


def _context() -> dict[str, object]:
    return {
        "cloudflare": CloudflareExposureSnapshot(
            configured=True,
            tunnels=(
                CloudflareTunnelObservation(
                    tunnel_id="tunnel",
                    name="tunnel",
                    status="healthy",
                ),
            ),
        ),
        "pfsense_dns": {
            "configured": True,
            "endpoint_status": {"system": {"observed": True}},
        },
    }


async def _base_payload(_request, *, redis_client, engine):
    del redis_client, engine
    return {"checks": {}, "version": "test"}


async def _observability_passthrough(payload):
    return {**payload, "checks": {**payload.get("checks", {}), "logfire": {"reachable": True}}}


@pytest.mark.asyncio
async def test_healthz_reuses_shared_provider_context_without_lightweight_reads(
    monkeypatch,
) -> None:
    standalone = AsyncMock(side_effect=AssertionError("standalone provider checks must not run"))
    monkeypatch.setattr(health_checks, "build_healthz_payload", _base_payload)
    monkeypatch.setattr(
        observability_health,
        "enrich_optional_observability_checks",
        _observability_passthrough,
    )
    monkeypatch.setattr(platform_health, "enrich_optional_platform_checks", standalone)
    context_task = asyncio.create_task(asyncio.sleep(0, result=_context()))

    payload = await health_board.build_extended_healthz(
        _request(),
        reconciliation_context=context_task,
    )

    standalone.assert_not_awaited()
    assert payload["checks"]["cloudflare"]["reused_from"] == "cloudflare_exposure"
    assert payload["checks"]["pfsense"]["reused_from"] == "pfsense_posture"


@pytest.mark.asyncio
async def test_healthz_subdeadline_does_not_cancel_shared_provider_context(
    monkeypatch,
) -> None:
    monkeypatch.setattr(health_checks, "build_healthz_payload", _base_payload)
    monkeypatch.setattr(
        observability_health,
        "enrich_optional_observability_checks",
        _observability_passthrough,
    )
    monkeypatch.setattr(
        health_board,
        "_HEALTHZ_OPTIONAL_ENRICHMENT_DEADLINE_SEC",
        0.01,
    )

    async def delayed_context():
        await asyncio.sleep(0.03)
        return _context()

    context_task = asyncio.create_task(delayed_context())
    payload = await health_board.build_extended_healthz(
        _request(),
        reconciliation_context=context_task,
    )

    assert payload["checks"]["cloudflare"]["error_kind"] == "deadline"
    assert payload["checks"]["pfsense"]["timed_out"] is True
    assert context_task.cancelled() is False
    assert await context_task == _context()


@pytest.mark.asyncio
async def test_standalone_healthz_keeps_lightweight_platform_path(monkeypatch) -> None:
    platform = AsyncMock(
        return_value={
            "checks": {
                "cloudflare": {"reachable": True},
                "pfsense": {"reachable": True},
            },
        },
    )
    monkeypatch.setattr(health_checks, "build_healthz_payload", _base_payload)
    monkeypatch.setattr(
        observability_health,
        "enrich_optional_observability_checks",
        _observability_passthrough,
    )
    monkeypatch.setattr(platform_health, "enrich_optional_platform_checks", platform)

    payload = await health_board.build_extended_healthz(_request())

    platform.assert_awaited_once()
    assert payload["checks"]["cloudflare"]["reachable"] is True
    assert payload["checks"]["pfsense"]["reachable"] is True
    assert "freebox" not in payload["checks"]


@pytest.mark.asyncio
async def test_standalone_healthz_keeps_the_freebox_edge_check(monkeypatch) -> None:
    # 28/11: the master smoke asserts checks.freebox on Cloud; the standalone path dropped it.
    freebox = {"skipped": True, "vantage_point": "fastapi_cloud", "reachable": None, "status_confirmed": False}
    platform = AsyncMock(return_value={"checks": {"cloudflare": {"reachable": True}, "pfsense": {"skipped": True}, "freebox": freebox}})
    monkeypatch.setattr(health_checks, "build_healthz_payload", _base_payload)
    monkeypatch.setattr(observability_health, "enrich_optional_observability_checks", _observability_passthrough)
    monkeypatch.setattr(platform_health, "enrich_optional_platform_checks", platform)

    payload = await health_board.build_extended_healthz(_request())

    assert payload["checks"]["freebox"] == freebox


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [False, True], ids=["deadline", "provider-error"])
async def test_board_waits_for_child_cleanup_on_failure(monkeypatch, fail) -> None:
    started = asyncio.Event()
    cleaned = set()

    async def hold(name):
        try:
            if name == "probes":
                started.set()
            await asyncio.Future()
        finally:
            await asyncio.sleep(0)
            cleaned.add(name)

    async def healthz(*_args, **_kwargs):
        await started.wait()
        if fail:
            raise RuntimeError("healthz failed")
        await hold("healthz")

    monkeypatch.setattr(catalog_routes, "fetch_catalog_routes", AsyncMock(return_value=[]))
    monkeypatch.setattr(homelab_health_evidence, "prepare_homelab_reconciliation_context", lambda *_args, **_kwargs: hold("context"))
    monkeypatch.setattr(homelab_health, "build_homelab_health_payload", lambda **_kwargs: hold("probes"))
    monkeypatch.setattr(health_board, "build_extended_healthz", healthz)
    monkeypatch.setattr(health_board, "build_runtime_snapshot", lambda _request: hold("runtime"))

    if fail:
        with pytest.raises(RuntimeError, match="healthz failed"):
            await health_board.build_health_board_snapshot(_request())
    else:
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.1):
                await health_board.build_health_board_snapshot(_request())

    assert cleaned >= {"context", "probes", "runtime"}


@pytest.mark.asyncio
async def test_reconciliation_failure_cancels_other_providers(monkeypatch) -> None:
    started = asyncio.Event()
    cleaned = asyncio.Event()
    task = None

    async def hold():
        nonlocal task
        task = asyncio.current_task()
        try:
            started.set()
            await asyncio.Future()
        finally:
            await asyncio.sleep(0)
            cleaned.set()

    async def fail():
        await started.wait()
        raise RuntimeError("catalog failed")

    monkeypatch.setattr(homelab_health_evidence, "fetch_runtime_service_catalog_v2", fail)
    monkeypatch.setattr(homelab_health_evidence, "observe_cloudflare_exposure", hold)
    monkeypatch.setattr(homelab_health_evidence, "fetch_homelab_topology", AsyncMock(return_value={}))
    monkeypatch.setattr(homelab_health_evidence, "observe_pfsense_dns_posture", AsyncMock(return_value={}))
    try:
        with pytest.raises(RuntimeError, match="catalog failed"):
            await homelab_health_evidence.prepare_homelab_reconciliation_context([])
        assert cleaned.is_set()
    finally:
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.asyncio
async def test_probe_runner_releases_network_task_after_peer_failure(monkeypatch) -> None:
    started = asyncio.Event()
    cleaned = asyncio.Event()
    task = None

    async def probe_public(client, _semaphore, _service):
        nonlocal task
        task = asyncio.current_task()
        try:
            started.set()
            await asyncio.Future()
        finally:
            await asyncio.sleep(0)
            if not client.is_closed:
                cleaned.set()

    async def fail_truenas(*_args, **_kwargs):
        await started.wait()
        raise RuntimeError("TrueNAS failed")

    monkeypatch.setattr(homelab_health, "_probe_public_service", probe_public)
    monkeypatch.setattr(homelab_health, "_probe_truenas", fail_truenas)
    try:
        with pytest.raises(RuntimeError, match="TrueNAS failed"):
            await homelab_health._run_refresh_probes(
                [SimpleNamespace(service_id="test")],
                [],
                public_eligible_count=1,
                internal_eligible_count=0,
                internal_enabled=False,
            )
        assert cleaned.is_set()
    finally:
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
