"""Opt-in TrueNAS-only alert transport: FastAPI -> private Apprise API -> Slack.

No user-controlled URLs, no public API route and no Slack credentials in payloads.
A Redis state machine suppresses repeated alerts across worker processes.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import re
import secrets
from typing import Any

import httpx

from nabla.api.external_probe_cache_redis import resolve_redis_client
from nabla.api.runtime_environment import (
    fastapi_cloud_runtime_detected,
    homelab_runtime_detected,
)

logger = logging.getLogger(__name__)

_ENV_ENABLED = "FASTAPI_APPRISE_NOTIFY_ENABLED"
_ENV_URL = "FASTAPI_APPRISE_NOTIFY_URL"
_ENV_WATCH = "FASTAPI_APPRISE_ALERT_SERVICE_IDS"
_ALLOWED_URLS = frozenset(
    {
        "http://apprise:8000/notify",
        "http://172.17.0.24:38080/notify",
    },
)
_ID = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?\Z")
_REDIS_PREFIX = "fastapi:alerts:apprise:v1:"
_STATE_TTL = 7 * 86400
_LOCK_TTL = 15
_MAX_NOTIFICATIONS_PER_REFRESH = 3
# Slack may have received an unconfirmed message: retrying at every 30 s board
# refresh would repeat it. Wait 5 min, then double up to one hour.
_PAUSE_KEY = f"{_REDIS_PREFIX}pause"
_FAILURES_KEY = f"{_REDIS_PREFIX}failures"
_FIRST_PAUSE = 300
_LONGEST_PAUSE = 3600
_FAILURE_RUNTIME_STATES = frozenset({"STOPPED", "FAILED", "ERROR", "CRASHED", "DOWN"})
_OK_RUNTIME_STATES = frozenset({"RUNNING", "HEALTHY", "ACTIVE", "UP"})
_TRUE = frozenset({"true", "1", "yes", "on"})


def configured() -> bool:
    """Fail closed on Cloud, even if an old copied env declares homelab."""
    if os.getenv(_ENV_ENABLED, "").strip().lower() not in _TRUE:
        return False
    if not homelab_runtime_detected():
        return False
    if fastapi_cloud_runtime_detected(os.getenv("APP_DOMAIN")):
        return False
    if os.getenv("FASTAPICLOUD_DEPLOYMENT_ID"):
        return False
    return os.getenv(_ENV_URL, "").strip() in _ALLOWED_URLS


def watched_ids() -> tuple[str, ...]:
    raw = os.getenv(_ENV_WATCH, "")
    values = tuple(
        dict.fromkeys(item.strip().lower() for item in raw.split(",") if item.strip()),
    )
    if len(values) > 30 or any(_ID.fullmatch(item) is None for item in values):
        return ()
    return values


def _auth() -> httpx.BasicAuth | None:
    username = os.getenv("FASTAPI_APPRISE_USERNAME", "")
    password = os.getenv("FASTAPI_APPRISE_PASSWORD", "")
    if bool(username) != bool(password):
        # A partial credential must never downgrade silently to anonymous.
        raise ValueError("incomplete apprise credentials")
    return httpx.BasicAuth(username, password) if username else None


async def check_status() -> bool:
    """Verify Apprise's API readiness, not downstream Slack delivery."""
    if not configured():
        return False
    try:
        async with httpx.AsyncClient(
            timeout=2.5,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            response = await client.get(
                os.environ[_ENV_URL].replace("/notify", "/status"),
                headers={"Accept": "application/json"},
                auth=_auth(),
            )
        if response.status_code != 200:
            return False
        try:
            body = response.json()
        except ValueError:
            return response.text.strip() == "OK"
        if not isinstance(body, dict):
            return False
        if "stateless_enabled" in body or "degraded" in body:
            return body.get("degraded") is not True and body.get("stateless_enabled") is True
        # Current Apprise API (no stateless_enabled key) reports health as status.details == ["OK"].
        status = body.get("status")
        return isinstance(status, dict) and status.get("details") == ["OK"]
    except (httpx.HTTPError, ValueError, OSError):
        return False


async def send_notification(
    title: str,
    message: str,
    *,
    level: str = "failure",
) -> bool:
    """Send only fixed, bounded text; destination Slack URL stays on Apprise."""
    if not configured() or level not in {"failure", "success", "warning", "info"}:
        return False
    # Never accept arbitrary URLs or attachments from callers.
    payload = {
        "title": title[:96],
        "body": message[:400],
        "type": level,
        "format": "text",
    }
    try:
        async with httpx.AsyncClient(
            timeout=3.0,
            trust_env=False,
            follow_redirects=False,
        ) as client:
            response = await client.post(
                os.environ[_ENV_URL],
                json=payload,
                auth=_auth(),  # type: ignore[arg-type]  # None = no auth, as in get(); the post() stub omits it
            )
        if not 200 <= response.status_code < 300:
            return False
        try:
            result = response.json()
        except ValueError:
            return True  # Apprise API v1 can return non-JSON success.
        if isinstance(result, dict):
            if result.get("success") is False or result.get("status") in {
                "error",
                "failed",
            }:
                return False
        return True
    except (httpx.HTTPError, ValueError, OSError):
        return False


def _observed_state(row: dict[str, Any]) -> str | None:
    """Alert only on fresh, actionable evidence; never infer DOWN from UNKNOWN."""
    if row.get("not_deployed") or row.get("skipped"):
        return None
    if row.get("lifecycle_state") in {"retired", "planned", "disabled"} or row.get(
        "lifecycle",
    ) in {"retired", "planned", "disabled"}:
        return None
    if row.get("schedule") == "night" and row.get("state") == "scheduled":
        return None
    if row.get("runtime_stale") or row.get("observation_stale") or row.get("direct_probe_stale") or row.get("internal_probe_stale"):
        return None
    state = row.get("effective_state") or row.get("state")
    runtime = str(row.get("runtime_state") or "").upper()
    if state == "fail" and (
        row.get("direct_state") == "fail"
        or (row.get("internal_state") == "fail" and row.get("internal_probe_execution") == "failed")
        or (row.get("runtime_reachable") is True and runtime in _FAILURE_RUNTIME_STATES)
    ):
        return "down"
    if state == "ok" and (row.get("direct_state") == "ok" or row.get("internal_state") == "ok" or (row.get("runtime_reachable") is True and runtime in _OK_RUNTIME_STATES)):
        return "up"
    return None


async def _release_lock(redis: Any, lock_key: str, token: str) -> None:
    try:
        await redis.eval(
            "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end",
            1,
            lock_key,
            token,
        )
    except Exception:
        logger.warning("apprise state lock release failed")


def _watched_states(snapshot: dict[str, Any], watch: tuple[str, ...]) -> dict[str, list[str | None]]:
    """Observed states of watched services from a complete, reconciled snapshot."""
    homelab = snapshot.get("homelab")
    if not isinstance(homelab, dict) or homelab.get("timed_out") or homelab.get("reconciled") is False:
        return {}
    rows = homelab.get("services")
    if not isinstance(rows, list):
        return {}
    by_id: dict[str, list[str | None]] = {}
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"] in watch:
            by_id.setdefault(row["id"], []).append(_observed_state(row))
    return by_id


async def _pause_deliveries(redis: Any) -> None:
    """Pause every alert, shared by all workers: an unconfirmed send is a transport failure."""
    failures = int(await redis.incr(_FAILURES_KEY))
    await redis.expire(_FAILURES_KEY, 2 * _LONGEST_PAUSE)
    pause = min(_FIRST_PAUSE * 2 ** min(failures - 1, 10), _LONGEST_PAUSE)
    await redis.set(_PAUSE_KEY, "1", ex=pause)
    logger.warning("apprise deliveries paused seconds=%d", pause)


async def _notify_transition(redis: Any, service_id: str, current: str, *, may_send: bool) -> bool | None:
    """Send one transition and record it: True once confirmed, None if unconfirmed."""
    state_key = f"{_REDIS_PREFIX}state:{service_id}"
    previous = await redis.get(state_key)
    if isinstance(previous, bytes):
        previous = previous.decode("ascii", "ignore")
    if previous == current:
        return False
    if previous is None and current == "up":
        # First healthy reading establishes a baseline, not a recovery.
        await redis.set(state_key, "up", ex=_STATE_TTL)
        return False
    if not may_send:
        return False
    is_down = current == "down"
    ok = await send_notification(
        f"Nabla · {'DOWN' if is_down else 'RECOVERED'} · {service_id}",
        f"Service: {service_id}\nState: {'confirmed failure' if is_down else 'recovered'}\nSource: FastAPI Sample homelab probes\nDashboard: https://fastapi-sample.albandrieu.com/api",  # Correction : description enrichie, accentuation du résumé
        level="failure" if is_down else "success",
    )
    if ok:
        await redis.set(state_key, current, ex=_STATE_TTL)
        await redis.delete(_FAILURES_KEY)
        return True
    logger.warning("apprise delivery unconfirmed service_id=%s", service_id)
    await _pause_deliveries(redis)
    return None


async def _delivery_store() -> Any | None:
    """Shared Redis state, or None when it is unavailable or deliveries are paused."""
    redis = resolve_redis_client()
    try:
        if redis is not None:
            return None if await redis.get(_PAUSE_KEY) else redis
    except Exception as exc:
        logger.warning("apprise pause unreadable error=%s", type(exc).__name__)
    logger.warning("apprise skipped: Redis state store is unavailable")
    return None


async def notify_snapshot(snapshot: dict[str, Any]) -> int:
    """Deliver up to three state transitions after the cache refresh completed.

    Redis state is changed only after Apprise acknowledges delivery. Missing
    Redis means no notifications, never an alert storm or a false success. An
    unconfirmed delivery ends the refresh and pauses the next ones.
    """
    watch = watched_ids() if configured() else ()
    by_id = _watched_states(snapshot, watch) if watch else {}
    if not by_id:
        return 0
    redis = await _delivery_store()
    if redis is None:
        return 0
    delivered = 0
    for service_id in watch:
        states = by_id.get(service_id) or []
        current = "down" if "down" in states else ("up" if states and all(state == "up" for state in states) else None)
        if current is None:
            continue
        lock_key = f"{_REDIS_PREFIX}lock:{service_id}"
        token = secrets.token_hex(16)
        try:
            locked = await redis.set(lock_key, token, ex=_LOCK_TTL, nx=True)
        except Exception:
            logger.warning("apprise skipped: Redis lock unavailable")
            return delivered
        if not locked:
            continue
        try:
            may_send = delivered < _MAX_NOTIFICATIONS_PER_REFRESH
            sent = await _notify_transition(redis, service_id, current, may_send=may_send)
            if sent is None:
                return delivered
            delivered += int(sent)
        except Exception:
            logger.warning(
                "apprise notification state handling failed service_id=%s",
                service_id,
            )
        finally:
            await _release_lock(redis, lock_key, token)
    return delivered


async def _main() -> int:
    parser = argparse.ArgumentParser(
        description="Private Apprise API probe from FastAPI Sample runtime",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--check",
        action="store_true",
        help="GET /status; no notification",
    )
    group.add_argument(
        "--send-test",
        action="store_true",
        help="Send one explicit test notification to Apprise",
    )
    args = parser.parse_args()
    if not configured():
        print("Apprise notification integration disabled or configured URL rejected")
        return 2
    if args.check:
        ready = await check_status()
        print("APPRISE_STATUS_OK" if ready else "APPRISE_STATUS_UNAVAILABLE")
        return 0 if ready else 1
    ok = await send_notification(
        "Nabla · Apprise integration test",
        "FastAPI Sample private notification integration test",
        level="info",
    )
    print("APPRISE_ACCEPTED" if ok else "APPRISE_NOT_CONFIRMED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
