"""Closed-schema service state relay: no private labels, replay or stale green."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
from pydantic import SecretStr
import pytest
from structlog.testing import capture_logs

from nabla import lifespan
from nabla.api import public_status_relay as relay
from nabla.api.public_status_relay_clock import WAKE_HOURS
from nabla.api import site_health_v2, site_health_visibility, ui_public_services
from nabla.route_policy import Credential, Visibility, route_policy_for

SECRET = "f" * 32
NOW = datetime.now(timezone.utc)
REVISION = "sha256:" + "b" * 64


def _entity(name, title, kind="Component"):
    return SimpleNamespace(kind=kind, metadata=SimpleNamespace(name=name, title=title))


CATALOG = SimpleNamespace(
    catalogRevision=REVISION,
    entities=[
        _entity("gatus", "Gatus"),
        _entity("immich", "Immich"),
        _entity("redis-a", "Redis"),
        _entity("redis-b", "Redis"),
        _entity("grafana", "Grafana"),
        _entity("owners", "Owners", kind="Group"),
    ],
)


def _view(services, **overrides):
    return {
        "schemaVersion": 2,
        "model": "public-service-overview",
        "catalogRevision": REVISION,
        "boardState": "fresh",
        "catalogSource": "backstage-v2",
        "services": services,
        **overrides,
    }


def test_public_view_rows_relay_only_fresh_unique_reviewed_names():
    services = [
        {"name": "Gatus", "kind": "Component", "state": "ok"},
        {"name": "Immich", "kind": "Component", "state": "fail"},
        {"name": "Redis", "kind": "Component", "state": "ok"},  # two entities share the title
        {"name": "Grafana", "kind": "Component", "state": "unknown"},  # receiver default
        {"name": "Owners", "kind": "Component", "state": "ok"},  # not a service kind
        {"name": "Elsewhere", "kind": "Component", "state": "ok"},  # not in the catalog
    ]
    assert relay.public_view_rows(_view(services), CATALOG) == [
        {"id": "gatus", "state": "ok", "age": 0},
        {"id": "immich", "state": "fail", "age": 0},
    ]
    for rejected in (
        _view(services, boardState="stale"),
        _view(services, catalogSource="bootstrap-snapshot"),
        _view(services, catalogRevision="sha256:" + "a" * 64),
        _view("not-a-list"),
        None,
    ):
        assert relay.public_view_rows(rejected, CATALOG) == []


def test_schema_rejects_leaks_duplicates_stale_and_bad_states():
    data = relay.build_payload(REVISION, [{"id": "gatus", "state": "ok", "age": 1}], now=NOW)
    assert relay.validate(data, now=NOW) == data
    for candidate in (
        {**data, "ip": "192.168.1.1"},
        {**data, "catalogRevision": "sha256:xyz"},
        {**data, "services": [{"id": "gatus", "state": "green", "age": 1}]},
        {**data, "services": [{"id": "gatus", "state": "ok", "age": True}]},
        {**data, "services": [{"id": "gatus", "state": [], "age": 1}]},
        {**data, "v": True},
        {**data, "services": data["services"] * 2},
        {**data, "observed_at": relay._iso(NOW - timedelta(minutes=8))},
    ):
        assert relay.validate(candidate, now=NOW) is None
    assert relay.validate(data, now=NOW + timedelta(seconds=relay.TTL)) is None


def test_hmac_receiver_requires_optin_identity_and_valid_signature(monkeypatch):
    monkeypatch.setenv("TRUENAS_SERVICE_STATUS_RELAY_ENABLED", "true")
    monkeypatch.setattr(relay, "get_settings", lambda: SimpleNamespace(truenas_federation_secret=SecretStr(SECRET)))
    monkeypatch.setattr(relay, "fastapi_cloud_runtime_detected", lambda _host=None: True)
    monkeypatch.setattr(relay, "_redis", _no_redis)
    relay._received = None
    app = FastAPI()
    relay.register_routes(app)
    client = TestClient(app)
    raw = json.dumps(relay.build_payload(REVISION, [{"id": "gatus", "state": "ok", "age": 1}], now=datetime.now(timezone.utc))).encode()
    headers = {relay.HEADER: relay.sign(raw, SECRET), "content-type": "application/json"}
    assert client.post(relay.PATH, content=raw, headers=headers).status_code == 202
    assert client.post(relay.PATH, content=raw, headers=headers).status_code == 409
    assert client.post(relay.PATH, content=raw, headers={relay.HEADER: relay.sign(raw, "g" * 32), "content-type": "application/json"}).status_code == 401
    assert client.post(relay.PATH, content=b"x" * (relay.MAX_BODY + 1), headers=headers).status_code == 413
    monkeypatch.setenv("TRUENAS_SERVICE_STATUS_RELAY_ENABLED", "false")
    assert client.post(relay.PATH, content=raw, headers=headers).status_code == 404
    relay._received = None


def test_receiver_keeps_the_last_batch_when_only_inactive_rows_arrive(monkeypatch):
    """24/12/2026 02:00 UTC : un lot de lignes inactives a effacé une centaine de verdicts."""
    monkeypatch.setenv("TRUENAS_SERVICE_STATUS_RELAY_ENABLED", "true")
    monkeypatch.setattr(relay, "get_settings", lambda: SimpleNamespace(truenas_federation_secret=SecretStr(SECRET)))
    monkeypatch.setattr(relay, "fastapi_cloud_runtime_detected", lambda _host=None: True)
    monkeypatch.setattr(relay, "_redis", _no_redis)
    monkeypatch.setattr(relay, "_received", None)
    app = FastAPI()
    relay.register_routes(app)
    client = TestClient(app)
    now = datetime.now(timezone.utc)

    def post(rows, at):
        raw = json.dumps(relay.build_payload(REVISION, rows, now=at)).encode()
        return client.post(relay.PATH, content=raw, headers={relay.HEADER: relay.sign(raw, SECRET), "content-type": "application/json"})

    good = [{"id": "gatus", "state": "ok", "age": 1}, {"id": "retired", "state": "inactive", "age": 1}]
    assert post(good, now - timedelta(seconds=30)).status_code == 202
    refused = post([{"id": "retired", "state": "inactive", "age": 1}], now)
    assert refused.status_code == 422
    assert relay._received["services"] == good
    # Une panne générale reste une preuve : elle doit remplacer le lot précédent.
    assert post([{"id": "gatus", "state": "fail", "age": 1}], now).status_code == 202


async def _no_redis():
    return None


@pytest.mark.asyncio
async def test_read_states_is_revision_bound_and_expiring(monkeypatch):
    monkeypatch.setattr(relay, "_redis", _no_redis)
    relay._received = relay.build_payload(REVISION, [{"id": "gatus", "state": "ok", "age": 2}], now=datetime.now(timezone.utc))
    states, age = await relay.read_states(REVISION)
    assert states == {"gatus": "ok"}
    assert 0 <= age < relay.FRESH_SECONDS
    observations, _ = await relay.read_observations(REVISION)
    assert observations["gatus"][0] == "ok"
    assert 2 <= observations["gatus"][1] < relay.FRESH_SECONDS
    assert await relay.read_states("sha256:" + "a" * 64) == ({}, 0.0)
    relay._received = None


@pytest.mark.asyncio
async def test_operator_view_keeps_failures_and_flags_stale_evidence(monkeypatch):
    """Une panne relayée reste « fail » ; une preuve âgée est « stale », jamais requalifiée."""
    monkeypatch.setenv("TRUENAS_SERVICE_STATUS_RELAY_ENABLED", "true")
    monkeypatch.setattr(relay, "_redis", _no_redis)
    relay._received = relay.build_payload(
        REVISION,
        [
            {"id": "reactive-resume", "state": "fail", "age": 2},
            {"id": "gatus", "state": "ok", "age": relay.FRESH_SECONDS + 60},
        ],
        now=datetime.now(timezone.utc),
    )
    try:
        view = await relay.operator_relay_view(REVISION)
        rows = {row["id"]: row for row in view["services"]}
        assert view["enabled"] is True
        assert rows["reactive-resume"]["state"] == "fail"
        assert rows["reactive-resume"]["stale"] is False
        assert rows["gatus"]["state"] == "ok"
        assert rows["gatus"]["stale"] is True
        # Révision inconnue ou consommateur désactivé : aucune donnée, jamais un faux vert.
        assert (await relay.operator_relay_view(None))["services"] == []
        monkeypatch.setenv("TRUENAS_SERVICE_STATUS_RELAY_ENABLED", "false")
        assert (await relay.operator_relay_view(REVISION)) == {"enabled": False, "fresh_seconds": relay.FRESH_SECONDS, "services": []}
    finally:
        relay._received = None


class _FailingRedis:
    """Redis qui échoue avec un message qui ne doit jamais être journalisé."""

    async def get(self, _key):
        raise ConnectionError("refused SENTINEL-MESSAGE-NOT-LOGGED")

    async def eval(self, *_args):
        raise TimeoutError("timeout SENTINEL-MESSAGE-NOT-LOGGED")


@pytest.mark.asyncio
async def test_storage_failures_are_logged_once_without_url_or_message(monkeypatch):
    async def failing():
        return _FailingRedis()

    monkeypatch.setattr(relay, "_redis", failing)
    monkeypatch.setattr(relay, "_storage_failure_logged_at", {})
    payload = relay.build_payload(REVISION, [{"id": "gatus", "state": "ok", "age": 2}], now=datetime.now(timezone.utc))
    with capture_logs() as logs:
        assert await relay.read_states(REVISION) == ({}, 0.0)
        assert await relay.read_states(REVISION) == ({}, 0.0)
        assert await relay._save(payload) is False
    failures = [entry for entry in logs if entry["event"] == "public_status_relay_storage_failed"]
    # Une ligne par chemin malgré deux lectures ; type d'exception seulement.
    assert [(entry["operation"], entry["error"]) for entry in failures] == [("read", "ConnectionError"), ("save", "TimeoutError")]
    assert "SENTINEL-MESSAGE-NOT-LOGGED" not in repr(logs)


def test_send_budget_is_spaced_and_capped(monkeypatch):
    """Hobby scales to zero: whatever triggers it, TrueNAS cannot keep Cloud awake."""
    monkeypatch.setattr(relay, "_sent_at", relay.deque())

    def send(now):
        due = relay.send_due(now)
        if due:
            relay._sent_at.append(now)
        return due

    assert send(0.0)
    assert not send(relay._MIN_GAP - 1)
    assert send(relay._MIN_GAP)
    # One rolling day of attempts every _MIN_GAP still sends at most the daily cap.
    assert sum(send(10_000.0 + i * relay._MIN_GAP) for i in range(int(86400 // relay._MIN_GAP))) <= relay._DAILY_SENDS
    assert 2 * len(WAKE_HOURS) <= relay._DAILY_SENDS  # every slot keeps its retry


@pytest.mark.asyncio
async def test_send_signs_public_rows_and_reports_cloud_acceptance(monkeypatch):
    monkeypatch.setattr(relay, "enabled_producer", lambda: True)
    monkeypatch.setattr(relay, "_secret", lambda: SECRET)
    monkeypatch.setattr(relay, "_sent_at", relay.deque())
    monkeypatch.setattr(relay, "get_settings", lambda: SimpleNamespace(truenas_federation_cloud_url="https://fastapi-sample.fastapicloud.dev"))
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(202)

    rows = [{"id": "gatus", "state": "ok", "age": 0}]
    transport = httpx.MockTransport(handler)
    assert await relay.send([], REVISION, transport=transport) == "no_evidence"
    assert await relay.send(rows, REVISION, transport=transport) == "sent"
    assert await relay.send(rows, REVISION, transport=transport) == "budget"  # spaced by _MIN_GAP
    assert len(seen) == 1
    request = seen[0]
    assert (request.method, request.url.host, request.url.path) == ("POST", "fastapi-sample.fastapicloud.dev", relay.PATH)
    assert request.headers[relay.HEADER] == relay.sign(request.content, SECRET)
    body = json.loads(request.content)
    assert (body["catalogRevision"], body["services"]) == (REVISION, rows)


@pytest.mark.asyncio
async def test_local_public_view_waits_for_a_fresh_board_in_process(monkeypatch):
    monkeypatch.setattr(relay, "_VIEW_RETRY_SECONDS", 0.0)
    boards = iter(["pending", "stale", "fresh"])
    app = FastAPI()

    @app.get("/api/ui/services")
    def view():
        return _view([], boardState=next(boards))

    assert (await relay._local_public_view(app))["boardState"] == "fresh"
    never = FastAPI()

    @never.get("/api/ui/services")
    def stale():
        return _view([], boardState="stale")

    assert await relay._local_public_view(never) is None


PARIS = ZoneInfo("Europe/Paris")


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2026, 11, 26, 6, 59, tzinfo=timezone.utc), datetime(2026, 11, 26, 8, tzinfo=PARIS)),
        (datetime(2026, 11, 26, 7, 0, tzinfo=timezone.utc), datetime(2026, 11, 26, 9, tzinfo=PARIS)),  # 08:00 is past
        (datetime(2026, 11, 26, 13, 0, tzinfo=timezone.utc), datetime(2026, 11, 26, 15, tzinfo=PARIS)),
        (datetime(2026, 11, 26, 22, 30, tzinfo=timezone.utc), datetime(2026, 11, 27, 0, tzinfo=PARIS)),  # minuit
        (datetime(2026, 7, 1, 5, 59, tzinfo=timezone.utc), datetime(2026, 7, 1, 8, tzinfo=PARIS)),  # CEST
    ],
)
def test_wake_slots_follow_paris_wall_clock(now, expected):
    slot = relay.next_wake(now)
    assert slot == expected
    assert (slot.astimezone(PARIS).hour, slot.astimezone(PARIS).minute) == (expected.hour, 0)


def test_relayed_states_outlive_the_longest_gap_between_slots():
    slot = relay.next_wake(datetime(2026, 1, 1, tzinfo=timezone.utc))
    gaps = []
    while slot.year == 2026:
        following = relay.next_wake(slot)
        # Same-tzinfo subtraction is wall-clock; compare real instants in UTC.
        gaps.append((following.astimezone(timezone.utc) - slot.astimezone(timezone.utc)).total_seconds())
        slot = following
    # Créneau horaire (décision du 20/12) : 2 h seulement la nuit du passage à
    # l'heure d'hiver, et jamais deux réveils au même instant à l'heure d'été.
    assert max(gaps) == 2 * 3600
    assert min(gaps) == 3600
    assert max(gaps) + 1800 <= relay.TTL
    assert len(WAKE_HOURS) <= relay._DAILY_SENDS


@pytest.mark.asyncio
async def test_wake_loop_retries_once_and_survives_errors(monkeypatch):
    outcomes = iter([RuntimeError("view failed"), "sent", asyncio.CancelledError()])
    calls = []

    async def wake_once(app):
        calls.append(app)
        outcome = next(outcomes)
        if isinstance(outcome, BaseException):
            raise outcome  # CancelledError stops the infinite clock
        return outcome

    monkeypatch.setattr(relay, "next_wake", lambda now: now)  # every slot is due now
    monkeypatch.setattr(relay, "_MIN_GAP", 0.0)
    monkeypatch.setattr(relay, "wake_once", wake_once)
    app = object()
    with pytest.raises(asyncio.CancelledError):
        await relay.run_wake_slots(app)
    # Slot 1: failure then retry succeeds; slot 2 starts afresh.
    assert calls == [app, app, app]


def test_wake_clock_starts_only_with_an_app_and_an_enabled_producer(monkeypatch):
    started = []

    def start(coroutine, *, name, tasks):
        coroutine.close()
        started.append(name)

    monkeypatch.setattr(lifespan, "cloud_background_workers_allowed", lambda: True)
    monkeypatch.setattr(lifespan, "_start_background_task", start)
    features = SimpleNamespace(observability=False)
    for enabled, app, expected in ((False, FastAPI(), []), (True, None, []), (True, FastAPI(), ["public-status-relay-wake-slots"])):
        monkeypatch.setattr(relay, "enabled_producer", lambda enabled=enabled: enabled)
        started.clear()
        lifespan._start_background_workers(features, None, [], app)
        assert started == expected


def test_route_never_falls_through_to_review():
    p = route_policy_for("/federation/services", method="POST")
    assert (p.visibility, p.credential) == (Visibility.SERVICE, Credential.FEDERATION_HMAC)
    assert route_policy_for("/federation/services", method="GET").visibility == Visibility.REVIEW
    # Retired on 27/11: no HMAC ingestion policy survives for the old TrueNAS aggregate path.
    assert route_policy_for("/federation/truenas", method="POST").credential is not Credential.FEDERATION_HMAC


def _lifecycle_entity(name, lifecycle):
    return SimpleNamespace(
        kind="Component",
        entityRef=f"component:default/{name}",
        spec={"lifecycle": lifecycle},
        metadata=SimpleNamespace(name=name, title=name.title()),
    )


def test_inactive_rows_carry_only_retired_unambiguous_names():
    catalog = SimpleNamespace(
        catalogRevision=REVISION,
        entities=[
            _lifecycle_entity("gatus", "production"),
            _lifecycle_entity("old-wiki", "retired"),
            _lifecycle_entity("legacy", "deprecated"),
        ],
    )
    assert relay.inactive_rows(catalog, {}, 12) == [
        {"id": "legacy", "state": "inactive", "age": 12},
        {"id": "old-wiki", "state": "inactive", "age": 12},
    ]
    # A board older than the relay TTL proves nothing current.
    assert relay.inactive_rows(catalog, {}, relay.TTL) == []


def test_inactive_rows_use_the_same_board_policy_as_public_projection():
    """Only proven not-deployed aliases and retired catalog entries are hidden."""
    catalog = SimpleNamespace(
        entities=[
            _lifecycle_entity("active", "production"),
            _lifecycle_entity("planned", "planned"),
            _lifecycle_entity("disabled", "disabled"),
            _lifecycle_entity("retired", "retired"),
            _lifecycle_entity("duplicate", "retired"),
            _lifecycle_entity("duplicate", "production"),
        ],
    )
    board = {
        "homelab": {
            "services": [
                {"id": "runtime-alias", "entity_ref": "component:default/planned", "not_deployed": True},
                {"id": "disabled", "not_deployed": False, "effective_state": "ok"},
                {"id": "active", "effective_state": "ok"},
            ],
        },
    }
    assert relay.inactive_rows(catalog, board, 8) == [
        {"id": "planned", "state": "inactive", "age": 8},
        {"id": "retired", "state": "inactive", "age": 8},
    ]
    assert relay.inactive_rows(catalog, board, True) == []
    assert relay.inactive_rows(catalog, board, -1) == []
    assert relay.inactive_rows(catalog, board, relay.TTL) == []


def test_inactive_visibility_contract_is_shared_without_circular_import():
    assert ui_public_services.inactive_entity_refs is site_health_visibility.inactive_entity_refs
    assert site_health_v2.entity_row_ids is site_health_visibility.entity_row_ids


def test_schema_accepts_the_inactive_state():
    data = relay.build_payload(REVISION, [{"id": "old-wiki", "state": "inactive", "age": 1}], now=NOW)
    assert relay.validate(data, now=NOW) == data


def test_inactive_rows_are_off_until_cloud_accepts_them(monkeypatch):
    monkeypatch.delenv("TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE", raising=False)
    assert relay._send_inactive() is False
    monkeypatch.setenv("TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE", "true")
    assert relay._send_inactive() is True


@pytest.mark.asyncio
async def test_relay_payload_is_cloud_only(monkeypatch):
    """Le runtime homelab sonde lui-même : aucune clé ``relay`` hors Cloud."""
    monkeypatch.setattr(relay, "fastapi_cloud_runtime_detected", lambda _host=None: False)
    assert await relay.operator_relay_payload() == {}


DETAIL = {"http": 503, "ms": 120, "tls": True, "direct": "fail", "lan": "ok", "runtime": "RUNNING", "lifecycle": "planned", "schedule": "night", "exposure": "public"}


def test_schema_accepts_bounded_details_and_legacy_rows():
    """Ancien producteur → nouveau Cloud : les lignes à trois clés restent valides."""
    legacy = relay.build_payload(REVISION, [{"id": "gatus", "state": "ok", "age": 1}], now=NOW)
    detailed = relay.build_payload(REVISION, [{"id": "gatus", "state": "fail", "age": 1, **DETAIL}], now=NOW)
    assert relay.validate(legacy, now=NOW) == legacy
    assert relay.validate(detailed, now=NOW) == detailed


@pytest.mark.parametrize(
    "extra",
    [
        {"url": "https://gatus.int.example"},
        {"host": "truenas.local"},
        {"port": 443},
        {"error": "connect to 192.168.1.10:443 refused"},
        {"runtime": "10.0.0.1"},
        {"direct": "green"},
        {"http": 700},
        {"http": True},
        {"ms": 1.5},
        {"ms": -1},
        {"tls": "yes"},
        {"lifecycle": "production"},
    ],
)
def test_schema_rejects_sensitive_or_unbounded_details(extra):
    """Un champ hors liste ou hors borne rejette tout le lot : aucun texte libre ne passe."""
    data = relay.build_payload(REVISION, [{"id": "gatus", "state": "ok", "age": 1, **extra}], now=NOW)
    assert relay.validate(data, now=NOW) is None
    # Une ligne sans les trois clés de base reste refusée, même avec des détails valides.
    assert relay.validate({**data, "services": [{"id": "gatus", **DETAIL}]}, now=NOW) is None


def test_row_detail_keeps_only_enums_and_bounded_integers():
    board_row = {
        "id": "gatus",
        "url": "https://gatus.example",
        "internal_endpoint_url": "http://192.168.1.10:8080",
        "error": "ConnectError: 192.168.1.10:8080",
        "reason": "free text",
        "http_status": 0,  # aucune réponse HTTP : rien à relayer
        "latency_ms": 12.4,
        "tls_trusted": None,
        "direct_state": "fail",
        "internal_state": "ok",
        "runtime_state": "running",
        "lifecycle": "disabled",
        "exposure_intent": "internal",
    }
    assert relay.row_detail(board_row) == {"ms": 12, "direct": "fail", "lan": "ok", "runtime": "RUNNING", "lifecycle": "disabled", "exposure": "internal"}
    assert relay.row_detail({"latency_ms": float("nan"), "runtime_state": "10.0.0.1", "schedule": "always"}) == {}
    assert relay.row_detail(None) == {}


def test_with_details_joins_board_rows_by_entity_ref():
    catalog = SimpleNamespace(entities=[_lifecycle_entity("honeypot", "production"), _lifecycle_entity("gatus", "production")])
    board = {"homelab": {"services": [{"id": "honeypot-public", "entity_ref": "component:default/honeypot", "http_status": 200, "direct_state": "ok"}]}}
    rows = [{"id": "honeypot", "state": "ok", "age": 3}, {"id": "gatus", "state": "warn", "age": 4}]
    assert relay.with_details(rows, catalog, board) == [
        {"id": "honeypot", "state": "ok", "age": 3, "http": 200, "direct": "ok"},
        {"id": "gatus", "state": "warn", "age": 4},
    ]


def test_encode_drops_details_before_exceeding_the_body_cap(monkeypatch):
    monkeypatch.setattr(relay, "MAX_BODY", 32768)  # plafond historique : 300 lignes détaillées le dépassent
    rows = [{"id": f"service-{index}", "state": "fail", "age": relay.TTL - 1, **DETAIL} for index in range(relay.MAX_ROWS)]
    raw = relay._encode(REVISION, rows)
    body = json.loads(raw)
    assert len(raw) <= relay.MAX_BODY
    assert all(set(row) == {"id", "state", "age"} for row in body["services"])
    assert relay.validate(body, now=datetime.now(timezone.utc)) is not None


def test_details_are_off_until_cloud_accepts_them(monkeypatch):
    """Nouveau producteur → ancien Cloud : sans l'option, le lot reste au schéma à trois clés."""
    monkeypatch.delenv("TRUENAS_SERVICE_STATUS_RELAY_SEND_DETAIL", raising=False)
    assert relay._send_detail() is False
    monkeypatch.setenv("TRUENAS_SERVICE_STATUS_RELAY_SEND_DETAIL", "true")
    assert relay._send_detail() is True


@pytest.mark.asyncio
async def test_operator_view_details_never_turn_stale_or_failed_evidence_green(monkeypatch):
    monkeypatch.setenv("TRUENAS_SERVICE_STATUS_RELAY_ENABLED", "true")
    monkeypatch.setattr(relay, "_redis", _no_redis)
    relay._received = relay.build_payload(
        REVISION,
        [
            {"id": "reactive-resume", "state": "fail", "age": 2, "http": 502, "runtime": "RUNNING"},
            {"id": "gatus", "state": "ok", "age": relay.FRESH_SECONDS + 60, "http": 200, "direct": "ok"},
        ],
        now=datetime.now(timezone.utc),
    )
    try:
        rows = {row["id"]: row for row in (await relay.operator_relay_view(REVISION))["services"]}
        assert rows["reactive-resume"] == {"id": "reactive-resume", "state": "fail", "age_seconds": 2, "stale": False, "http": 502, "runtime": "RUNNING"}
        assert (rows["gatus"]["state"], rows["gatus"]["stale"], rows["gatus"]["http"]) == ("ok", True, 200)
        # Les consommateurs historiques ne voient que l'état et l'âge.
        states, _elapsed = await relay.read_observations(REVISION)
        assert states == {"reactive-resume": ("fail", 2), "gatus": ("ok", relay.FRESH_SECONDS + 60)}
    finally:
        relay._received = None


DIGEST = "sha256:" + "c" * 64


@pytest.mark.parametrize(
    ("image", "accepted"),
    [
        ("grafana/loki:3.7.11", True),
        ("ghcr.io/owner/app:1.2@" + DIGEST, True),
        ("redis@" + DIGEST, True),
        ("docker.io/library/redis:7", True),
        ("grafana/loki", False),  # non épinglée
        ("10.0.0.1/app:1", False),  # registre privé par IP
        ("registry.lan/app:1", False),  # registre privé par nom
        ("10.0.0.1:5000/app:1", False),  # hôte:port
        ("localhost/app:1", False),
        ("user:secret@host/app:1", False),
        ("app:${TAG}", False),
        ("x" * 301, False),
        (None, False),
    ],
)
def test_relayed_images_are_public_and_pinned(image, accepted):
    assert relay.relay_image_ok(image) is accepted


def test_schema_accepts_optional_images_and_rejects_leaky_ones():
    rows = [{"id": "gatus", "state": "ok", "age": 1}]
    image = {"ref": "resource:default/loki", "image": "grafana/loki:3.7.11", "age": 30}
    data = relay.build_payload(REVISION, rows, now=NOW, images=[image])
    assert relay.validate(data, now=NOW) == data
    # Sans image, la clé est absente : schéma historique inchangé.
    assert "images" not in relay.build_payload(REVISION, rows, now=NOW, images=[])
    for bad in (
        {**image, "image": "registry.lan/loki:3"},
        {**image, "ref": "loki"},
        {**image, "ref": "resource:default/Loki"},
        {**image, "age": relay.TTL},
        {**image, "age": True},
        {**image, "host": "truenas.lan"},
        {"ref": image["ref"], "image": image["image"]},
    ):
        assert relay.validate({**data, "images": [bad]}, now=NOW) is None
    assert relay.validate({**data, "images": [image, image]}, now=NOW) is None
    assert relay.validate({**data, "images": "grafana/loki:3"}, now=NOW) is None
    assert relay.validate({**data, "extra": []}, now=NOW) is None


@pytest.mark.asyncio
async def test_relayed_images_are_cloud_only_revision_bound_and_aged(monkeypatch):
    monkeypatch.setenv("TRUENAS_SERVICE_STATUS_RELAY_ENABLED", "true")
    monkeypatch.setattr(relay, "_redis", _no_redis)
    monkeypatch.setattr(relay, "fastapi_cloud_runtime_detected", lambda _host=None: True)
    relay._received = relay.build_payload(
        REVISION,
        [{"id": "gatus", "state": "ok", "age": 1}],
        now=datetime.now(timezone.utc) - timedelta(seconds=10),
        images=[{"ref": "resource:default/loki", "image": "grafana/loki:3.7.11", "age": 30}],
    )
    try:
        images = await relay.relayed_images(REVISION)
        assert images["resource:default/loki"][0] == "grafana/loki:3.7.11"
        assert 40 <= images["resource:default/loki"][1] <= 45  # âge d'origine + délai depuis observed_at
        assert await relay.relayed_images("sha256:" + "d" * 64) == {}
        assert await relay.relayed_images(None) == {}
        monkeypatch.setattr(relay, "fastapi_cloud_runtime_detected", lambda _host=None: False)
        assert await relay.relayed_images(REVISION) == {}
    finally:
        relay._received = None


def test_encode_drops_images_before_rows():
    rows = [{"id": f"service-{index}", "state": "ok", "age": 1, **DETAIL} for index in range(relay.MAX_ROWS)]
    images = [{"ref": f"component:default/service-{index}", "image": f"ghcr.io/owner/service-{index}:1.0.0@{DIGEST}", "age": 1} for index in range(relay.MAX_ROWS)]
    body = json.loads(relay._encode(REVISION, rows, images))
    assert "images" not in body
    assert len(body["services"]) == relay.MAX_ROWS
