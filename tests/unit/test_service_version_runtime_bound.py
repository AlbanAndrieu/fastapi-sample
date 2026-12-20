"""Rapport de versions : une lecture TrueNAS lente (Cloud, WAN) ne bloque plus la réponse."""

from __future__ import annotations

import asyncio
import time

import pytest

from nabla.api import service_version_drift as drift
from nabla.api.homelab_runtime_models import TrueNASRuntimeSnapshot

_FAST = TrueNASRuntimeSnapshot(observed_at="2026-12-20T00:00:00Z", configured=True, reachable=True)


@pytest.mark.asyncio
async def test_slow_truenas_read_returns_an_unreachable_snapshot_within_the_bound(monkeypatch):
    async def slow():
        await asyncio.sleep(5)
        return _FAST

    monkeypatch.setattr(drift, "fetch_truenas_runtime", slow)
    monkeypatch.setattr(drift, "_RUNTIME_WAIT_SECONDS", 0.05)
    started = time.monotonic()
    snapshot = await drift._bounded_truenas_runtime()
    assert time.monotonic() - started < 1
    assert snapshot.configured and not snapshot.reachable
    assert snapshot.error == "TrueNAS runtime read exceeded 0.05s"


@pytest.mark.asyncio
async def test_fast_truenas_read_is_returned_unchanged(monkeypatch):
    async def fast():
        return _FAST

    monkeypatch.setattr(drift, "fetch_truenas_runtime", fast)
    assert await drift._bounded_truenas_runtime() is _FAST


@pytest.mark.asyncio
async def test_version_report_uses_the_bounded_runtime_read(monkeypatch):
    seen = {}

    async def catalog():
        return {"entities": []}

    async def bounded():
        seen["bounded"] = True
        return _FAST

    async def sources(_products):
        return {"prs": [], "complete": True, "scan_state": "unknown", "lts": {}}

    monkeypatch.setattr(drift, "fetch_catalog_v2_source", catalog)
    monkeypatch.setattr(drift, "_bounded_truenas_runtime", bounded)
    monkeypatch.setattr(drift, "_fetch_sources", sources)
    monkeypatch.setattr(drift, "project_version_report", lambda *a, **k: {"ok": True})
    assert await drift.build_service_version_report() == {"ok": True}
    assert seen == {"bounded": True}
