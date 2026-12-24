"""Hermetic contracts: Slack notifications require fresh evidence and Redis."""

from __future__ import annotations

import httpx
import pytest

from nabla.api import apprise_notifications as alerts


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.expiry: dict[str, int] = {}

    async def set(self, key: str, value: str, *, ex: int, nx: bool = False) -> bool:
        if nx and key in self.values:
            return False
        self.values[key] = value
        self.expiry[key] = ex
        return True

    async def incr(self, key: str) -> int:
        self.values[key] = str(int(self.values.get(key, "0")) + 1)
        return int(self.values[key])

    async def expire(self, key: str, seconds: int) -> None:
        self.expiry[key] = seconds

    async def delete(self, key: str) -> None:
        self.values.pop(key, None)

    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    async def eval(self, _script: str, _keys: int, key: str, token: str) -> int:
        if self.values.get(key) == token:
            self.values.pop(key, None)
            return 1
        return 0


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FASTAPI_RUNTIME_MODE", "homelab")
    monkeypatch.setenv("APP_DOMAIN", "fastapi-sample.albandrieu.com")
    monkeypatch.setenv("FASTAPI_APPRISE_NOTIFY_ENABLED", "true")
    monkeypatch.setenv("FASTAPI_APPRISE_NOTIFY_URL", "http://apprise:8000/notify")
    monkeypatch.setenv("FASTAPI_APPRISE_ALERT_SERVICE_IDS", "redis,gatus")
    monkeypatch.delenv("FASTAPICLOUD_DEPLOYMENT_ID", raising=False)
    monkeypatch.delenv("FASTAPI_APPRISE_USERNAME", raising=False)
    monkeypatch.delenv("FASTAPI_APPRISE_PASSWORD", raising=False)


def _row(service_id: str, state: str, **extra: object) -> dict:
    direct = {"ok": "ok", "fail": "fail"}.get(state)
    return {
        "id": service_id,
        "state": state,
        "direct_state": direct,
        "direct_probe_stale": False,
        "observation_stale": False,
        "runtime_stale": False,
        **extra,
    }


def _snapshot(*rows: dict, **flags: object) -> dict:
    return {"homelab": {"services": list(rows), "reconciled": True, **flags}}


def test_disabled_and_cloud_are_fail_closed(
    monkeypatch: pytest.MonkeyPatch,
    configured: None,
) -> None:
    assert alerts.configured() is True
    monkeypatch.setenv("FASTAPICLOUD_DEPLOYMENT_ID", "cloud-instance")
    assert alerts.configured() is False
    monkeypatch.delenv("FASTAPICLOUD_DEPLOYMENT_ID")
    monkeypatch.setenv("FASTAPI_RUNTIME_MODE", "cloud")
    assert alerts.configured() is False
    monkeypatch.setenv("FASTAPI_RUNTIME_MODE", "homelab")
    monkeypatch.setenv("FASTAPI_APPRISE_NOTIFY_URL", "https://example.net/notify")
    assert alerts.configured() is False
    monkeypatch.setenv("FASTAPI_APPRISE_NOTIFY_ENABLED", "false")
    assert alerts.configured() is False


@pytest.mark.parametrize(
    "row",
    [
        _row("redis", "unknown"),
        _row("redis", "warn"),
        _row("redis", "fail", lifecycle_state="retired"),
        _row("redis", "fail", lifecycle="disabled"),
        _row("redis", "fail", not_deployed=True),
        _row("redis", "fail", skipped=True),
        _row("redis", "fail", runtime_stale=True),
        _row("redis", "fail", direct_probe_stale=True),
        _row("redis", "fail", observation_stale=True),
        _row("redis", "fail", direct_state=None),
        _row("redis", "scheduled", schedule="night"),
    ],
)
def test_unconfirmed_or_intentionally_inactive_never_alerts(row: dict) -> None:
    assert alerts._observed_state(row) is None


def test_runtime_only_is_accepted_when_true_nas_fresh() -> None:
    row = _row(
        "redis",
        "fail",
        direct_state=None,
        runtime_reachable=True,
        runtime_state="STOPPED",
    )
    assert alerts._observed_state(row) == "down"
    row["runtime_state"] = "RUNNING"
    row["state"] = "ok"
    assert alerts._observed_state(row) == "up"


@pytest.mark.asyncio
async def test_state_transitions_deduplicated_and_recovery_only_after_down(
    monkeypatch: pytest.MonkeyPatch,
    configured: None,
) -> None:
    redis = FakeRedis()
    sent: list[tuple[str, str, str]] = []

    async def fake_send(title: str, message: str, *, level: str) -> bool:
        sent.append((title, message, level))
        assert "slack://" not in message and "hooks.slack.com" not in message
        return True

    monkeypatch.setattr(alerts, "resolve_redis_client", lambda: redis)
    monkeypatch.setattr(alerts, "send_notification", fake_send)
    healthy = _snapshot(_row("redis", "ok"))
    failed = _snapshot(_row("redis", "fail"))
    assert await alerts.notify_snapshot(healthy) == 0
    assert sent == []
    assert await alerts.notify_snapshot(failed) == 1
    assert await alerts.notify_snapshot(failed) == 0
    assert await alerts.notify_snapshot(healthy) == 1
    assert await alerts.notify_snapshot(healthy) == 0
    assert [level for _, _, level in sent] == ["failure", "success"]


@pytest.mark.asyncio
async def test_failed_delivery_does_not_consume_transition(
    monkeypatch: pytest.MonkeyPatch,
    configured: None,
) -> None:
    redis = FakeRedis()
    calls = 0

    async def send(_title: str, _message: str, *, level: str) -> bool:
        nonlocal calls
        calls += 1
        return calls > 1

    monkeypatch.setattr(alerts, "resolve_redis_client", lambda: redis)
    monkeypatch.setattr(alerts, "send_notification", send)
    failed = _snapshot(_row("redis", "fail"))
    assert await alerts.notify_snapshot(failed) == 0
    redis.values.pop(alerts._PAUSE_KEY)  # the pause expires
    assert await alerts.notify_snapshot(failed) == 1
    assert calls == 2


@pytest.mark.asyncio
async def test_unconfirmed_delivery_never_repeats_at_every_refresh(
    monkeypatch: pytest.MonkeyPatch,
    configured: None,
) -> None:
    """Slack may already have the message: retries are spaced out, whatever the service."""
    redis = FakeRedis()
    attempts: list[str] = []
    confirmed = False

    async def send(title: str, _message: str, *, level: str) -> bool:
        attempts.append(title)
        return confirmed

    monkeypatch.setattr(alerts, "resolve_redis_client", lambda: redis)
    monkeypatch.setattr(alerts, "send_notification", send)
    failed = _snapshot(_row("redis", "fail"), _row("gatus", "fail"))
    pauses = []
    for _ in range(6):
        for _refresh in range(3):
            assert await alerts.notify_snapshot(failed) == 0
        pauses.append(redis.expiry[alerts._PAUSE_KEY])
        redis.values.pop(alerts._PAUSE_KEY)
    assert len(attempts) == 6  # one per pause, neither per refresh nor per service
    assert pauses == [300, 600, 1200, 2400, 3600, 3600]
    assert not any(key.startswith(f"{alerts._REDIS_PREFIX}lock:") for key in redis.values)

    confirmed = True
    assert await alerts.notify_snapshot(failed) == 2  # nothing was lost
    assert alerts._FAILURES_KEY not in redis.values


@pytest.mark.asyncio
async def test_missing_redis_and_stale_homelab_do_not_send(
    monkeypatch: pytest.MonkeyPatch,
    configured: None,
) -> None:
    monkeypatch.setattr(alerts, "resolve_redis_client", lambda: None)
    failed = _row("redis", "fail")
    assert await alerts.notify_snapshot(_snapshot(failed)) == 0
    assert await alerts.notify_snapshot(_snapshot(failed, reconciled=False)) == 0
    assert await alerts.notify_snapshot(_snapshot(failed, timed_out=True)) == 0


@pytest.mark.asyncio
async def test_http_transport_never_sends_slack_url_to_apprise(
    monkeypatch: pytest.MonkeyPatch,
    configured: None,
) -> None:
    recorded: list[httpx.Request] = []

    def responder(request: httpx.Request) -> httpx.Response:
        recorded.append(request)
        if request.method == "GET":
            return httpx.Response(
                200,
                json={"stateless_enabled": True, "degraded": False},
            )
        assert request.url.path == "/notify"
        assert b'"urls"' not in request.content
        assert b'"type":"failure"' in request.content
        return httpx.Response(200, json={"success": True})

    # Use a transport factory instead of real network; no Slack notification.
    real_client = httpx.AsyncClient

    def fake_client(*_args: object, **_kwargs: object) -> httpx.AsyncClient:
        return real_client(transport=httpx.MockTransport(responder))

    monkeypatch.setattr(alerts.httpx, "AsyncClient", fake_client)
    assert await alerts.check_status() is True
    assert await alerts.send_notification("Fail", "Redis down", level="failure") is True
    assert [req.url.path for req in recorded] == ["/status", "/notify"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("details", "expected"),
    [(["OK"], True), (["CONFIG_PERMISSION_ISSUE"], False)],
)
async def test_status_accepts_current_apprise_payload(
    monkeypatch: pytest.MonkeyPatch,
    configured: None,
    details: list[str],
    expected: bool,
) -> None:
    # Shape returned by the running Apprise API: no stateless_enabled/degraded keys.
    payload = {
        "config_lock": False,
        "stateful_enabled": False,
        "status": {"persistent_storage": True, "can_write_config": False, "details": details},
    }
    real_client = httpx.AsyncClient

    def fake_client(*_args: object, **_kwargs: object) -> httpx.AsyncClient:
        return real_client(transport=httpx.MockTransport(lambda _req: httpx.Response(200, json=payload)))

    monkeypatch.setattr(alerts.httpx, "AsyncClient", fake_client)
    assert await alerts.check_status() is expected


@pytest.mark.asyncio
async def test_partial_auth_fails_without_anonymous_fallback(
    monkeypatch: pytest.MonkeyPatch,
    configured: None,
) -> None:
    monkeypatch.setenv("FASTAPI_APPRISE_USERNAME", "operator")
    monkeypatch.delenv("FASTAPI_APPRISE_PASSWORD", raising=False)
    assert await alerts.send_notification("x", "y") is False
    assert await alerts.check_status() is False
