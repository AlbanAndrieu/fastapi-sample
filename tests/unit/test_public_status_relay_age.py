"""H05 relay producer: malformed snapshot ages must never hide cloud rows."""

from math import ceil
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from nabla.api import health_board, site_architecture_catalog, site_health_v2
from nabla.api import public_status_relay as relay
from nabla.api import public_status_relay_coverage as coverage


REVISION = "sha256:" + "b" * 64


def _entity(name: str, lifecycle: str):
    return SimpleNamespace(
        kind="Component",
        entityRef=f"component:default/{name}",
        metadata=SimpleNamespace(name=name, title=name.title()),
        spec={"lifecycle": lifecycle},
    )


def _producer(monkeypatch, board):
    catalog = SimpleNamespace(
        catalogRevision=REVISION,
        entities=[_entity("active", "production"), _entity("retired", "retired")],
    )
    view = {
        "catalogRevision": REVISION,
        "boardState": "fresh",
        "catalogSource": "backstage-v2",
        "services": [{"name": "Active", "state": "ok"}],
    }
    monkeypatch.setattr(relay, "enabled_producer", lambda: True)
    monkeypatch.setattr(relay, "_send_inactive", lambda: True)
    monkeypatch.setattr(relay, "_local_public_view", AsyncMock(return_value=view))
    monkeypatch.setattr(
        site_architecture_catalog,
        "fetch_site_catalog_v2",
        AsyncMock(return_value=catalog),
    )
    monkeypatch.setattr(
        health_board,
        "peek_public_health_board_snapshot",
        AsyncMock(return_value=board),
    )
    monkeypatch.setattr(
        site_health_v2,
        "project_site_health_v2",
        lambda *_: SimpleNamespace(
            observations=[
                SimpleNamespace(
                    entityRef="component:default/active",
                    state="ok",
                    ageSeconds=None,
                ),
            ],
        ),
    )
    sender = AsyncMock(return_value="sent")
    monkeypatch.setattr(relay, "send", sender)
    return sender


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid_age",
    [None, True, False, -1, "10", float("nan"), float("inf"), float("-inf")],
)
async def test_bad_snapshot_age_cannot_promote_active_or_inactive(
    monkeypatch,
    invalid_age,
):
    board = {"state": "fresh", "age_seconds": invalid_age, "homelab": {"services": []}}
    sender = _producer(monkeypatch, board)

    assert await relay.wake_once(None) == "no_evidence"
    sender.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("valid_age", [0.0, 0.1, 9.2, 150.25])
async def test_fractional_board_age_rounds_up_in_both_relay_rows(
    monkeypatch,
    valid_age,
):
    board = {"state": "fresh", "age_seconds": valid_age, "homelab": {"services": []}}
    sender = _producer(monkeypatch, board)

    assert await relay.wake_once(None) == "sent"
    args, _ = sender.await_args
    assert args == (
        [
            {"id": "active", "state": "ok", "age": ceil(valid_age)},
            {"id": "retired", "state": "inactive", "age": ceil(valid_age)},
        ],
        REVISION,
    )


@pytest.mark.asyncio
async def test_old_snapshot_age_cannot_relay_inactive(monkeypatch):
    board = {"state": "stale", "age_seconds": relay.TTL, "homelab": {"services": []}}
    sender = _producer(monkeypatch, board)

    assert await relay.wake_once(None) == "no_evidence"
    sender.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case", "expected_filter"),
    [
        ("unobserved", "filtered_unobserved"),
        ("mismatch", "filtered_state_mismatch"),
        ("expired", "filtered_expired"),
    ],
)
async def test_relay_filter_receipt_is_aggregated_and_does_not_log_names(
    monkeypatch,
    case,
    expected_filter,
):
    board_age = relay.TTL if case == "expired" else 7
    sender = _producer(
        monkeypatch,
        {"state": "fresh", "age_seconds": board_age, "homelab": {"services": []}},
    )
    observations = (
        []
        if case == "unobserved"
        else [
            SimpleNamespace(
                entityRef="component:default/active",
                state="warn" if case == "mismatch" else "ok",
                ageSeconds=None,
            ),
        ]
    )
    monkeypatch.setattr(
        site_health_v2,
        "project_site_health_v2",
        lambda *_: SimpleNamespace(observations=observations),
    )
    recorded = []
    monkeypatch.setattr(
        "nabla.utils.logger.logger",
        SimpleNamespace(info=lambda event, **fields: recorded.append((event, fields))),
    )

    assert await relay.wake_once(None) == "no_evidence"
    sender.assert_not_awaited()
    assert len(recorded) == 1
    event, fields = recorded[0]
    assert event == "public_status_relay_rows"
    assert fields["view_rows"] == fields["candidates"] == 1
    assert fields["matched"] == 0
    assert fields[expected_filter] == 1
    assert fields["inactive_added"] == (0 if case == "expired" else 1)
    assert fields["rows"] == fields["matched"] + fields["inactive_added"]
    assert all(isinstance(value, int) and not isinstance(value, bool) for value in fields.values())


def _services(monkeypatch, sender, count: int) -> None:
    """Same producer, with ``count`` services observed as ``ok``."""
    names = [f"service{index}" for index in range(count)]
    catalog = SimpleNamespace(catalogRevision=REVISION, entities=[_entity(name, "production") for name in names])
    view = {
        "catalogRevision": REVISION,
        "boardState": "fresh",
        "catalogSource": "backstage-v2",
        "services": [{"name": name.title(), "state": "ok"} for name in names],
    }
    observations = [SimpleNamespace(entityRef=f"component:default/{name}", state="ok", ageSeconds=1) for name in names]
    monkeypatch.setattr(relay, "_local_public_view", AsyncMock(return_value=view))
    monkeypatch.setattr(site_architecture_catalog, "fetch_site_catalog_v2", AsyncMock(return_value=catalog))
    monkeypatch.setattr(site_health_v2, "project_site_health_v2", lambda *_: SimpleNamespace(observations=observations))
    sender.reset_mock()


@pytest.mark.asyncio
async def test_a_sudden_drop_is_relayed_only_once_confirmed(monkeypatch):
    """24/12/2026 04:00 UTC : 52 états actifs ont remplacé les 109 de l'heure précédente."""
    monkeypatch.setattr(coverage, "_last_active", 0)
    monkeypatch.setattr(coverage, "_unconfirmed", False)
    sender = _producer(monkeypatch, {"state": "fresh", "age_seconds": 1, "homelab": {"services": []}})

    async def slot(count: int) -> str:
        _services(monkeypatch, sender, count)
        return await relay.wake_once(None)

    assert await slot(109) == "sent"
    assert await slot(107) == "sent"  # ordinary variation
    assert await slot(52) == "partial_evidence"
    sender.assert_not_awaited()
    assert await slot(108) == "sent"  # the retry sees everything again
    assert await slot(52) == "partial_evidence"
    assert await slot(50) == "sent"  # confirmed: the relay is never blocked
    assert len(sender.await_args.args[0]) == 50
    assert await slot(50) == "sent"
