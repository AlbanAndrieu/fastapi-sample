"""TrueNAS-only, passive WAN relay consumption during the existing Cloud wake slot."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
import hmac
import json
import os
from typing import Any

import httpx

from nabla.api import cloud_external_status_relay as relay
from nabla.api import public_status_relay
from nabla.api.catalog_routes import CatalogRoute, fetch_catalog_routes
from nabla.api.runtime_environment import fastapi_cloud_runtime_detected, homelab_runtime_detected
from nabla.utils.environment import env_bool

_REDIS_KEY = "health:v1:cloud-external-status:latest"
_CLOUD_URL = "https://fastapi-sample.fastapicloud.dev"
_STORAGE_LIMIT = 2 * relay.MAX_BODY + 256
# A single persistent signed envelope is the watermark. Compare exact old bytes
# (not merely a timestamp) so concurrent workers cannot overwrite a newer lot.
_CAS = """
local current = redis.call('GET', KEYS[1])
if ARGV[1] == 'missing' then
    if current then return 0 end
elseif not current or current ~= ARGV[2] then
    return 0
end
redis.call('SET', KEYS[1], ARGV[3])
return 1
"""


def _credentials() -> tuple[str, str] | None:
    if not env_bool("CLOUD_EXTERNAL_STATUS_RELAY_CONSUMER_ENABLED") or not homelab_runtime_detected() or fastapi_cloud_runtime_detected():
        return None
    if not public_status_relay.enabled_producer():
        # No independent wake schedule or alternate Cloud origin.
        return None
    token = os.getenv("CLOUD_EXTERNAL_RELAY_READ_TOKEN", "")
    key = os.getenv("CLOUD_EXTERNAL_RELAY_SIGNING_KEY", "")
    forward = public_status_relay._secret()
    if min(len(token), len(key)) < 32 or hmac.compare_digest(token.encode(), key.encode()) or forward in (token, key):
        return None
    return token, key


def enabled_consumer() -> bool:
    return _credentials() is not None


def _redis() -> Any | None:
    try:
        from nabla.api.external_probe_cache_redis import resolve_redis_client  # noqa: PLC0415 -- Redis remains optional.

        return resolve_redis_client()
    except (ImportError, RuntimeError):
        return None


async def _durable_storage(redis: Any) -> bool:
    """Require acknowledged disk persistence before accepting a watermark.

    RDB alone can roll the watermark backwards after a Redis crash. Do not
    alter shared Redis persistence here; activation requires explicit review.
    """
    try:
        async with asyncio.timeout(0.5):
            mode = await redis.config_get("appendonly")
            sync = await redis.config_get("appendfsync")

        def value(config: dict[str | bytes, Any], name: str) -> str:
            result = config.get(name, config.get(name.encode(), ""))
            return result.decode() if isinstance(result, bytes) else str(result)

        return value(mode, "appendonly") == "yes" and value(sync, "appendfsync") == "always"
    except Exception:
        return False


async def _read(redis: Any, key: str) -> tuple[str | None, relay.Batch | None]:
    raw = await asyncio.wait_for(redis.get(_REDIS_KEY), timeout=0.5)
    if raw is None:
        return None, None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if not isinstance(raw, str) or len(raw.encode()) > _STORAGE_LIMIT:
        raise ValueError("invalid stored relay envelope")
    envelope = json.loads(raw)
    if not isinstance(envelope, dict) or set(envelope) != {"raw", "signature"}:
        raise ValueError("invalid stored relay envelope")
    batch = relay.decode_signed_batch(envelope["raw"].encode(), envelope["signature"], key)
    return raw, batch


async def _download(token: str, *, transport: httpx.AsyncBaseTransport | None = None) -> tuple[bytes, str] | None:
    async with asyncio.timeout(10), httpx.AsyncClient(timeout=8.0, follow_redirects=False, trust_env=False, transport=transport) as client:
        async with client.stream("GET", _CLOUD_URL + relay.PATH, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}) as response:
            if response.status_code != 200:
                return None
            signatures = response.headers.get_list(relay.HEADER)
            if len(signatures) != 1 or len(signatures[0]) != 71:
                return None
            raw = bytearray()
            async for chunk in response.aiter_bytes():
                if len(raw) + len(chunk) > relay.MAX_BODY:
                    return None
                raw.extend(chunk)
            return bytes(raw), signatures[0]


async def pull_once(*, routes: Sequence[CatalogRoute] | None = None, transport: httpx.AsyncBaseTransport | None = None) -> str:
    """One bounded GET, only invoked after a successful forward-relay POST.

    Redis is required: no process-local watermark, no replacement on error.
    """
    credentials = _credentials()
    if credentials is None:
        return "disabled"
    token, key = credentials
    redis = _redis()
    if redis is None or not await _durable_storage(redis):
        return "storage_unavailable"
    try:
        old_raw, previous = await _read(redis, key)
    except Exception:
        return "storage_unavailable"
    try:
        catalog = routes if routes is not None else await asyncio.wait_for(fetch_catalog_routes(), timeout=5.0)
        if not catalog:
            return "catalog_unavailable"
        downloaded = await _download(token, transport=transport)
        if downloaded is None:
            return "unavailable"
        body, signature = downloaded
        relay.verify_batch(body, signature, key, routes=catalog, now=datetime.now(UTC), previous=previous)
    except (ValueError, TypeError, TimeoutError, httpx.HTTPError):
        return "rejected_or_unavailable"
    envelope = json.dumps({"raw": body.decode(), "signature": signature}, separators=(",", ":"))
    try:
        result = await asyncio.wait_for(
            redis.eval(_CAS, 1, _REDIS_KEY, "missing" if old_raw is None else "present", old_raw or "", envelope),
            timeout=0.5,
        )
    except Exception:
        return "storage_unavailable"
    return "accepted" if result == 1 else "superseded"


def project_batch(batch: relay.Batch, *, now: datetime, revision: str) -> dict[str, Any]:
    """The WAN outcome is independent of LAN and always carries origin age."""
    if batch.catalogRevision != revision or batch.observed_at > now + timedelta(seconds=60):
        return {"state": "catalog_or_clock_mismatch", "slots": []}
    batch_stale = batch.expires_at <= now
    slots: list[dict[str, Any]] = []
    for slot in batch.slots:
        age = max(0, int((now - slot.observed_at).total_seconds())) if slot.observed_at is not None else None
        stale = batch_stale or (age is not None and age >= relay.TTL.total_seconds())
        slots.append(
            {
                "id": slot.service_id,
                "reason": slot.reason,
                "accessExpected": slot.access_expected,
                "ageSeconds": age,
                "stale": stale,
                "axes": slot.axes.model_dump(),
            },
        )
    return {
        "state": "stale" if batch_stale else "fresh",
        "catalogRevision": revision,
        "observedAt": batch.observed_at.isoformat(),
        "eligible": batch.eligible,
        "observed": batch.observed,
        "freshObserved": sum(slot["reason"] == "observed" and not slot["stale"] for slot in slots),
        "slots": slots,
    }


async def operator_view(revision: str | None) -> dict[str, Any] | None:
    """A cache-only OWNER projection: no outbound GET, no catalog fetch."""
    if not env_bool("CLOUD_EXTERNAL_STATUS_RELAY_CONSUMER_ENABLED") or not homelab_runtime_detected() or fastapi_cloud_runtime_detected():
        return None
    credentials = _credentials()
    if credentials is None or revision is None:
        return {"state": "not_run", "slots": []}
    redis = _redis()
    if redis is None:
        return {"state": "storage_unavailable", "slots": []}
    try:
        _, batch = await _read(redis, credentials[1])
    except Exception:
        return {"state": "storage_unavailable", "slots": []}
    if batch is None:
        return {"state": "not_run", "slots": []}
    return project_batch(batch, now=datetime.now(UTC), revision=revision)
