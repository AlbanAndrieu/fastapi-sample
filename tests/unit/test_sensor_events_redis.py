"""Contrat de /events et /queue-status : publication Redis correcte, 503 sans fuite si Redis tombe."""

import importlib
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from server_app import app

redis_module = importlib.import_module("nabla.api.demo.socket.redis")
sensor = importlib.import_module("nabla.api.demo.sensor")


@pytest.fixture
def client(unit_ops_access):
    # /events est une démo DIAGNOSTIC : clé diagnostics requise.
    return TestClient(app, raise_server_exceptions=False, headers=unit_ops_access)


def test_post_event_publishes_the_event_on_the_event_channel(client, monkeypatch):
    fake = AsyncMock()
    monkeypatch.setattr(redis_module, "redis", fake)

    response = client.post("/events", json={"temperature": 21.5})

    assert response.status_code == 200
    channel, payload = fake.publish.await_args.args
    # Régression : l'événement était passé comme canal et publish appelait None.json() (500).
    assert channel == redis_module.REDIS_EVENT_CHANNEL
    assert '"temperature":21.5' in payload


@pytest.mark.parametrize(
    ("method", "path", "module", "attribute"),
    [("POST", "/events", redis_module, "redis"), ("GET", "/queue-status", sensor, "redis")],
)
def test_redis_outage_is_a_503_without_debug_wording(client, monkeypatch, method, path, module, attribute):
    fake = AsyncMock()
    fake.publish.side_effect = RedisConnectionError("boom")
    fake.llen.side_effect = RedisConnectionError("boom")
    monkeypatch.setattr(module, attribute, fake)

    response = client.request(method, path, json={} if method == "POST" else None)

    assert response.status_code == 503
    assert "internal server error" not in response.text.lower()
    assert "boom" not in response.text
