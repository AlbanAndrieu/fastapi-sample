"""Contract tests for the isolated reverse relay (no live network or credentials)."""

import asyncio
from datetime import UTC, datetime, timedelta
import json
import secrets

from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
import httpx
import pytest

from nabla.api import cloud_external_status_consumer as consumer
from nabla.api import cloud_external_status_relay as relay
from nabla.api import health_routes
from nabla.api.catalog_routes import CatalogRoute
from nabla.api.public_status_relay import sign
from nabla.route_policy import Credential, Visibility, route_policy_for

NOW = datetime(2026, 12, 26, 10, tzinfo=UTC)
REVISION = "sha256:" + "a" * 64


def route(name: str = "keycloak", **kwargs) -> CatalogRoute:
    return CatalogRoute(
        entity_ref=f"component:default/{name}",
        service_id=name,
        name=name,
        hostnames=(f"{name}.example.org",),
        visibility="public",
        catalog_revision=REVISION,
        **kwargs,
    )


def row(target: CatalogRoute, **updates) -> dict:
    return {
        "id": target.service_id,
        "url": target.public_https_probe_url,
        "probe_observed_at": NOW.isoformat(),
        "probe_source": "origin",
        "probe_stale": False,
        "dns_state": "ok",
        "dns_resolved": ["1.1.1.1"],
        "tls_trusted": True,
        "http_status": 200,
        "state": "ok",
        "error": "must not leave Cloud",
        **updates,
    }


def test_projection_has_every_public_slot_and_no_private_or_relayed_evidence():
    keycloak = route(access_required=True)
    private = route("private").model_copy(update={"visibility": "lan"})
    relay_only = route("storage")
    blocked = route("blocked")
    missing = route("missing")
    tasks = [keycloak, private, relay_only, blocked, missing]
    batch = relay.build_batch(
        tasks,
        [
            row(keycloak, cloudflare_access_signal=True, cloudflare_service_token_rejected=True, origin_reached=False),
            row(private),
            row(relay_only, probe_source="relay"),
            row(blocked, dns_resolved=["172.17.0.24"]),
        ],
        now=NOW,
    )
    assert batch is not None
    assert (batch.eligible, batch.observed) == (4, 1)
    assert [slot.reason for slot in batch.slots] == ["observed", "relayed", "blocked", "not_sampled"]
    axes = batch.slots[0].axes
    assert (axes.dns, axes.tls, axes.access, axes.token, axes.http) == ("pass", "pass", "denied", "fail", "not_run")
    assert axes.tunnel == axes.policy == "unknown"
    raw, signature = relay.encode(batch, secrets.token_hex(32))
    assert signature.startswith("sha256=")
    for forbidden in (b"example.org", b"172.17.0.24", b"1.1.1.1", b"must not leave Cloud", b"component:default/private"):
        assert forbidden not in raw


def test_signature_revision_expiry_replay_and_strict_schema():
    target = route()
    key = secrets.token_hex(32)
    batch = relay.build_batch([target], [row(target)], now=NOW)
    assert batch is not None
    raw, signature = relay.encode(batch, key)
    assert relay.verify_batch(raw, signature, key, routes=[target], now=NOW) == batch
    for wrong_signature in (sign(raw, key), sign(raw, secrets.token_hex(32), domain=relay.DOMAIN)):
        with pytest.raises(ValueError):
            relay.verify_batch(raw, wrong_signature, key, routes=[target], now=NOW)
    with pytest.raises(ValueError):
        relay.verify_batch(raw, signature, key, routes=[target], now=NOW + relay.TTL)
    with pytest.raises(ValueError):
        relay.verify_batch(raw, signature, key, routes=[target], now=NOW, previous=batch)
    with pytest.raises(ValueError):
        relay.verify_batch(raw, signature, key, routes=[target.model_copy(update={"catalog_revision": "sha256:" + "b" * 64})], now=NOW)
    data = json.loads(raw)
    for invalid in ({**data, "audience": "cloud"}, {**data, "slots": data["slots"] * 2}, {**data, "secret": "not allowed"}):
        tampered = json.dumps(invalid).encode()
        with pytest.raises(ValueError):
            relay.verify_batch(tampered, sign(tampered, key, domain=relay.DOMAIN), key, routes=[target], now=NOW)


def test_no_fresh_or_unverified_catalog_batch():
    target = route()
    assert relay.build_batch([target], [row(target, probe_source="memory")], now=NOW) is None
    assert relay.build_batch([target], [row(target), row(target)], now=NOW) is None
    assert relay.build_batch([target.model_copy(update={"catalog_revision": None})], [row(target)], now=NOW) is None
    assert relay.build_batch([target], [row(target, probe_observed_at=(NOW - relay.TTL).isoformat())], now=NOW) is None


def test_cloud_read_is_cache_only_and_dedicated(monkeypatch):
    app = FastAPI()
    relay.register_routes(app)
    client = TestClient(app)
    monkeypatch.delenv("CLOUD_EXTERNAL_STATUS_RELAY_ENABLED", raising=False)
    assert client.get(relay.PATH).status_code == 404
    monkeypatch.setenv("CLOUD_EXTERNAL_STATUS_RELAY_ENABLED", "true")
    monkeypatch.setattr(relay, "fastapi_cloud_runtime_detected", lambda: True)
    monkeypatch.setattr(relay, "homelab_runtime_detected", lambda: False)
    bearer, key = secrets.token_hex(32), secrets.token_hex(32)
    monkeypatch.setenv("CLOUD_EXTERNAL_RELAY_READ_TOKEN", bearer)
    monkeypatch.setenv("CLOUD_EXTERNAL_RELAY_SIGNING_KEY", key)
    monkeypatch.setattr(relay, "_cache", {})
    monkeypatch.delenv("REDIS_URL", raising=False)
    headers = {"Authorization": f"Bearer {bearer}"}
    assert client.get(relay.PATH).status_code == 401
    assert client.get(relay.PATH, headers=headers).status_code == 503
    target = route()
    now = datetime.now(UTC)
    relay.capture([target], [row(target, probe_observed_at=now.isoformat())], checked_at=now.isoformat())
    response = client.get(relay.PATH, headers=headers)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    verified = relay.verify_batch(response.content, response.headers[relay.HEADER], key, routes=[target], now=now)
    assert verified.observed_at == now
    assert client.get(relay.PATH, headers=headers).content == response.content
    monkeypatch.setattr(relay, "homelab_runtime_detected", lambda: True)
    assert client.get(relay.PATH, headers=headers).status_code == 404
    policy = route_policy_for(relay.PATH, method="GET")
    assert (policy.visibility, policy.credential) == (Visibility.SERVICE, Credential.WAN_RELAY_READ)


class FakeWanRedis:
    def __init__(self):
        self.raw = None
        self.fail = False
        self.durable = True
        self.race = False

    async def config_get(self, name):
        return {name: ("yes" if name == "appendonly" else "always") if self.durable else "no"}

    async def get(self, _key):
        if self.fail:
            raise OSError("private failure")
        return self.raw

    async def eval(self, _script, count, _key, mode, old, updated):
        assert count == 1
        if self.fail:
            raise OSError("private failure")
        if self.race or (mode == "missing" and self.raw is not None) or (mode == "present" and self.raw != old):
            return 0
        self.raw = updated
        return 1


@pytest.mark.asyncio
async def test_consumer_persists_signed_watermark_rejects_replay_and_preserves_failures(monkeypatch):
    target = route(access_required=True)
    key, token = secrets.token_hex(32), secrets.token_hex(32)
    redis = FakeWanRedis()
    monkeypatch.setattr(consumer, "_credentials", lambda: (token, key))
    monkeypatch.setattr(consumer, "_redis", lambda: redis)
    now = datetime.now(UTC) - timedelta(seconds=2)
    batch = relay.build_batch([target], [row(target, probe_observed_at=now.isoformat(), http_status=503, state="fail", origin_reached=True)], now=now)
    assert batch is not None
    raw, signature = relay.encode(batch, key)
    requests = []

    def respond(request):
        requests.append(request)
        assert request.url == httpx.URL("https://fastapi-sample.fastapicloud.dev" + relay.PATH)
        assert request.headers["Authorization"] == f"Bearer {token}"
        return httpx.Response(200, content=raw, headers={relay.HEADER: signature})

    transport = httpx.MockTransport(respond)
    assert await consumer.pull_once(routes=[target], transport=transport) == "accepted"
    stored = redis.raw
    assert stored and token not in stored and key not in stored
    # Another invocation (including an app restart) recovers its watermark from Redis.
    assert await consumer.pull_once(routes=[target], transport=transport) == "rejected_or_unavailable"
    assert redis.raw == stored
    view = consumer.project_batch(batch, now=now, revision=REVISION)
    assert view["freshObserved"] == 1 and view["slots"][0]["axes"]["http"] == "fail"
    stale = consumer.project_batch(batch, now=now + relay.TTL, revision=REVISION)
    assert stale["state"] == "stale" and stale["freshObserved"] == 0
    assert stale["slots"][0]["axes"]["http"] == "fail" and stale["slots"][0]["stale"] is True
    assert consumer.project_batch(batch, now=now, revision="sha256:" + "b" * 64)["slots"] == []
    redis.fail = True
    assert await consumer.pull_once(routes=[target], transport=transport) == "storage_unavailable"
    redis.fail = False
    redis.durable = False
    assert await consumer.pull_once(routes=[target], transport=transport) == "storage_unavailable"
    assert len(requests) == 2 and redis.raw == stored


@pytest.mark.asyncio
async def test_consumer_rejects_redirect_invalid_signature_and_concurrent_write(monkeypatch):
    target = route()
    key, token = secrets.token_hex(32), secrets.token_hex(32)
    redis = FakeWanRedis()
    monkeypatch.setattr(consumer, "_credentials", lambda: (token, key))
    monkeypatch.setattr(consumer, "_redis", lambda: redis)
    now = datetime.now(UTC)
    batch = relay.build_batch([target], [row(target, probe_observed_at=now.isoformat())], now=now)
    assert batch is not None
    raw, signature = relay.encode(batch, key)
    calls = []

    def redirect(request):
        calls.append(request)
        return httpx.Response(302, headers={"Location": "https://other.invalid/private"})

    assert await consumer.pull_once(routes=[target], transport=httpx.MockTransport(redirect)) == "unavailable"
    assert len(calls) == 1 and redis.raw is None

    invalid = httpx.MockTransport(lambda _request: httpx.Response(200, content=raw, headers={relay.HEADER: sign(raw, secrets.token_hex(32), domain=relay.DOMAIN)}))
    assert await consumer.pull_once(routes=[target], transport=invalid) == "rejected_or_unavailable"
    assert redis.raw is None

    valid = httpx.MockTransport(lambda _request: httpx.Response(200, content=raw, headers={relay.HEADER: signature}))
    redis.race = True
    assert await consumer.pull_once(routes=[target], transport=valid) == "superseded"
    assert redis.raw is None


@pytest.mark.asyncio
async def test_wan_projection_is_owner_only_and_does_not_mutate_shared_snapshot(monkeypatch):
    snapshot = {"catalog_revision": REVISION, "services": [{"id": "keycloak", "state": "ok"}]}
    request = Request({"type": "http", "headers": []})
    response = Response()
    calls = []

    async def operator_view(revision):
        calls.append(revision)
        return {"state": "fresh", "slots": [{"id": "keycloak", "axes": {"http": "fail"}}]}

    monkeypatch.setattr(consumer, "operator_view", operator_view)
    monkeypatch.setattr(health_routes, "owner_ui_authenticated", lambda *_args: False)
    assert await health_routes._project_owner_cloud_wan(request, response, snapshot) is snapshot
    assert calls == []
    monkeypatch.setattr(health_routes, "owner_ui_authenticated", lambda *_args: True)
    projected = await health_routes._project_owner_cloud_wan(request, response, snapshot)
    assert calls == [REVISION]
    assert projected["cloudExternalRelay"]["slots"][0]["axes"]["http"] == "fail"
    assert projected["services"][0]["state"] == "ok"
    assert "cloudExternalRelay" not in snapshot
    assert "no-store" in response.headers["cache-control"]


def test_vercel_public_failure_and_bypass_are_separate_relay_axes():
    site = route("site-alban", external_hosted=True).model_copy(update={"hostnames": ("www.albanandrieu.com",)})
    batch = relay.build_batch([site], [row(site, http_status=429, state="fail", vercel_bypass_state="pass", authenticated_http_status=200)], now=NOW)
    assert batch is not None
    assert (batch.slots[0].axes.http, batch.slots[0].axes.token) == ("fail", "pass")


def test_relay_rotating_wave_preserves_fresh_origin_age_but_not_blocked_slots():
    one, two = route("one"), route("two")
    first = relay.build_batch([one, two], [row(one)], now=NOW)
    later = NOW + timedelta(minutes=5)
    second = relay.build_batch([one, two], [row(two, probe_observed_at=later.isoformat(), state="fail", http_status=500)], now=later)
    assert first is not None and second is not None
    merged = relay.merge_observations(second, first)
    assert merged.observed == 2
    assert merged.slots[0].observed_at == NOW
    assert merged.slots[1].axes.http == "fail"
    blocked = relay.build_batch([one, two], [row(one, dns_resolved=["172.17.0.24"]), row(two, probe_observed_at=later.isoformat())], now=later)
    assert blocked is not None
    assert relay.merge_observations(blocked, first).slots[0].reason == "blocked"


@pytest.mark.asyncio
async def test_producer_shared_cache_survives_replica_change(monkeypatch):
    class SharedRedis:
        raw = None

        async def get(self, _key):
            return self.raw

        async def eval(self, _script, _count, _key, mode, old, new, _ttl):
            if (mode == "missing" and self.raw is not None) or (mode == "present" and old != self.raw):
                return 0
            self.raw = new
            return 1

    redis = SharedRedis()
    monkeypatch.setenv("REDIS_URL", "redis://example.invalid")
    key = secrets.token_hex(32)
    monkeypatch.setattr(relay, "_credentials", lambda: (secrets.token_hex(32), key))
    monkeypatch.setattr(relay.public_status_relay, "_redis", lambda: asyncio.sleep(0, result=redis))
    one, two = route("one"), route("two")
    await relay.capture_shared([one, two], [row(one)], checked_at=NOW.isoformat())
    monkeypatch.setattr(relay, "_cache", {})  # another replica has no local state.
    later = NOW + timedelta(minutes=5)
    await relay.capture_shared([one, two], [row(two, probe_observed_at=later.isoformat(), state="fail", http_status=500)], checked_at=later.isoformat())
    _, batch = await relay._read_shared(redis, key)
    assert batch is not None
    assert batch.observed == 2
    assert batch.slots[0].observed_at == NOW
    assert batch.slots[1].axes.http == "fail"
