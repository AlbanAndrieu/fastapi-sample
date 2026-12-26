"""Regression tests for bounded rotating homelab service probes."""

from __future__ import annotations

from pathlib import Path

import pytest

from nabla.api import homelab_health
from nabla.api import homelab_probe_policy
from nabla.api import homelab_probe_evidence
from nabla.api.catalog_routes import CatalogRoute
from tests.unit.catalog_v2_fixture import service as v2_service


# Deployment-unit probePolicy (rank, position) of the nabla-compose catalog.
_V2_PROBE_POLICY = {
    "garage": (0, 0),
    "garage-admin": (0, 1),
    "garage-webui": (0, 2),
    "postgresql": (3, 0),
    "redis": (4, 0),
    "vaultwarden": (6, 0),
    "sentry": (7, 0),
    "prometheus": (8, 0),
    "grafana": (9, 0),
    "n8n": (10, 0),
    "pyroscope": (11, 0),
}


def _service(service_id: str, port: int, *, priority: int | None = None) -> CatalogRoute:
    rank, position = (priority, 0) if priority is not None else _V2_PROBE_POLICY.get(service_id, (None, 0))
    return v2_service(service_id, backend=("172.17.0.24", port), rank=rank, position=position)


def test_probe_subset_keeps_priority_services_and_rotates_remainder(
    monkeypatch,
) -> None:
    services = [
        _service("postgresql", 5432),
        _service("redis", 6379),
        *[_service(f"service-{index}", 20000 + index) for index in range(20)],
    ]

    first = homelab_probe_policy.select_probe_subset(
        services,
        limit=12,
        now=0.0,
    )
    second = homelab_probe_policy.select_probe_subset(
        services,
        limit=12,
        now=31.0,
    )

    first_ids = {service.service_id for service in first}
    second_ids = {service.service_id for service in second}
    assert len(first) == 12
    assert len(second) == 12
    assert {"postgresql", "redis"} <= first_ids
    assert {"postgresql", "redis"} <= second_ids
    assert first_ids != second_ids


def test_probe_subset_deduplicates_service_ids_before_sampling() -> None:
    first = _service("duplicate", 20001)
    duplicate = _service("duplicate", 29999)
    services = [
        first,
        duplicate,
        *[_service(f"service-{index}", 21000 + index) for index in range(20)],
    ]

    selected = homelab_probe_policy.select_probe_subset(
        services,
        limit=12,
        now=0.0,
    )

    selected_ids = [service.service_id for service in selected]
    assert len(selected_ids) == len(set(selected_ids)) == 12
    chosen = next(service for service in selected if service.service_id == "duplicate")
    assert chosen.backend_port == first.backend_port


def test_probe_cache_metadata_exposes_source_age_and_ttl() -> None:
    payload = {
        "truenas": {},
        "services": [],
        "public_probe_results": [],
        "internal_services": [],
        "probe_summary": {"public": {}, "internal": {}},
    }

    copied = homelab_health._copy_payload(
        payload,
        cache_source="memory",
        cache_age_seconds=12.4,
    )

    assert copied["probe_cache"] == {
        "source": "memory",
        "age_seconds": 12.4,
        "ttl_seconds": 30.0,
        "stale": False,
    }


def test_probe_limits_keep_one_refresh_bounded() -> None:
    assert homelab_probe_policy.MAX_PROBE_CONCURRENCY == 4
    assert homelab_probe_policy.INTERNAL_PROBE_CONCURRENCY == 16
    assert homelab_probe_policy.MAX_INTERNAL_PROBES_PER_REFRESH == 48
    # Worst case: every LAN probe hits its timeout, the batch still fits the budget.
    worst_case = homelab_probe_policy.MAX_INTERNAL_PROBES_PER_REFRESH / homelab_probe_policy.INTERNAL_PROBE_CONCURRENCY * homelab_probe_policy.INTERNAL_PROBE_TIMEOUT_SEC
    assert worst_case <= homelab_probe_policy.SERVICE_FANOUT_BUDGET_SEC
    assert homelab_probe_policy.MAX_PUBLIC_PROBES_PER_REFRESH == 12
    assert homelab_probe_policy.INTERNAL_PROBE_TIMEOUT_SEC == 1.0
    assert homelab_probe_policy.PUBLIC_PROBE_TIMEOUT_SEC == 3.0
    assert homelab_probe_policy.SERVICE_FANOUT_BUDGET_SEC == 4.0


def test_garage_private_apis_remain_in_internal_sampling_under_load() -> None:
    services = [
        _service("garage", 3900),
        _service("garage-admin", 3903),
        _service("garage-webui", 3909),
        *[_service(f"background-{index}", 22000 + index) for index in range(80)],
    ]

    for now in (0.0, 31.0, 300.0):
        selected = homelab_probe_policy.select_probe_subset(
            services,
            limit=homelab_probe_policy.MAX_INTERNAL_PROBES_PER_REFRESH,
            now=now,
        )
        assert {"garage", "garage-admin", "garage-webui"} <= {item.service_id for item in selected}
        assert len(selected) == homelab_probe_policy.MAX_INTERNAL_PROBES_PER_REFRESH


def test_private_garage_is_not_eligible_for_public_probing() -> None:
    admin = _service("garage-admin", 3903)
    s3 = _service("garage", 3900)
    assert admin.public is False
    assert s3.public is False
    assert admin.public_https_probe_url is None
    assert s3.public_https_probe_url is None


def test_full_priority_budget_never_starves_unrelated_services() -> None:
    priority_ids = [
        "postgresql",
        "redis",
        "n8n",
        "prometheus",
        "grafana",
        "sentry",
        "pyroscope",
        "cloudflared",
        "garage-admin",
        "vaultwarden",
        "garage",
        "garage-webui",
    ]
    services = [
        *[_service(service_id, 23000 + i) for i, service_id in enumerate(priority_ids)],
        *[_service(f"background-{i}", 24000 + i) for i in range(16)],
    ]
    selections = [homelab_probe_policy.select_probe_subset(services, limit=12, now=30.0 * i) for i in range(14)]
    assert all(len(batch) == 12 for batch in selections)
    assert all({"garage", "garage-admin", "garage-webui"} <= {service.service_id for service in batch} for batch in selections)
    assert any(service.service_id.startswith("background-") for batch in selections for service in batch)
    assert {service.service_id for batch in selections for service in batch} == {service.service_id for service in services}
    assert (
        homelab_probe_policy.estimated_probe_interval_seconds(
            services[-1],
            eligible_services=services,
            limit=12,
        )
        is not None
    )


def test_empty_probe_budget_is_safe() -> None:
    services = [_service("garage", 3900)]
    assert homelab_probe_policy.select_probe_subset(services, limit=0) == []
    assert (
        homelab_probe_policy.estimated_probe_interval_seconds(
            services[0],
            eligible_services=services,
            limit=0,
        )
        is None
    )


def test_small_probe_budgets_keep_rotation_math_safe() -> None:
    services = [
        _service("garage", 3900),
        _service("garage-admin", 3903),
        _service("garage-webui", 3909),
        *[_service(f"background-{index}", 25000 + index) for index in range(4)],
    ]

    one_slot = homelab_probe_policy.select_probe_subset(services, limit=1, now=0.0)
    assert len(one_slot) == 1
    assert (
        homelab_probe_policy.estimated_probe_interval_seconds(
            services[-1],
            eligible_services=services,
            limit=1,
        )
        is None
    )

    four_slots = homelab_probe_policy.select_probe_subset(services, limit=4, now=0.0)
    assert len(four_slots) == 4
    assert {"garage", "garage-admin", "garage-webui"} <= {item.service_id for item in four_slots}
    assert (
        homelab_probe_policy.estimated_probe_interval_seconds(
            services[-1],
            eligible_services=services,
            limit=4,
        )
        is not None
    )


@pytest.mark.parametrize("limit", [1, 2, 3])
def test_saturated_tiny_budgets_report_no_rotation_interval(limit: int) -> None:
    services = [
        _service("garage", 3900),
        _service("postgresql", 5432),
        _service("redis", 6379),
        _service("background-0", 26000),
    ]

    selected = homelab_probe_policy.select_probe_subset(services, limit=limit, now=0.0)

    assert [item.service_id for item in selected] == ["garage", "postgresql", "redis"][:limit]
    assert (
        homelab_probe_policy.estimated_probe_interval_seconds(
            services[-1],
            eligible_services=services,
            limit=limit,
        )
        is None
    )


def test_priority_overflow_is_ranked_and_independent_of_catalog_order() -> None:
    ranked = list(_V2_PROBE_POLICY)
    background = [_service(f"background-{i}", 27000 + i) for i in range(16)]
    catalog_orders = [ranked, list(reversed(ranked)), sorted(ranked)]

    for order in catalog_orders:
        services = [*[_service(service_id, 28000 + i) for i, service_id in enumerate(order)], *background]

        selected = homelab_probe_policy.select_probe_subset(services, limit=12, now=0.0)
        rotated = homelab_probe_policy.rotated_priority_ids(services, limit=12)

        assert [item.service_id for item in selected[:10]] == ranked[:10]
        assert rotated == ["pyroscope"]
        for service_id in rotated:
            demoted = next(item for item in services if item.service_id == service_id)
            assert (
                homelab_probe_policy.estimated_probe_interval_seconds(
                    demoted,
                    eligible_services=services,
                    limit=12,
                )
                == homelab_probe_policy.HEALTH_CACHE_TTL_SEC * 9
            )


def test_rotated_priority_ids_empty_when_budget_fits() -> None:
    services = [_service("garage", 3900), _service("n8n", 5678)]

    assert homelab_probe_policy.rotated_priority_ids(services, limit=12) == []
    assert homelab_probe_policy.rotated_priority_ids(services, limit=0) == []


def test_evidence_coverage_excludes_stale_and_deadline_samples() -> None:
    rows = [
        {"id": "garage", "probe_source": "origin", "probe_stale": False},
        {"id": "garage-admin", "probe_source": "memory", "probe_stale": False},
        {"id": "garage-webui", "probe_source": "memory", "probe_stale": True},
        {"id": "other", "probe_source": "deadline", "probe_stale": False},
    ]
    summary = homelab_probe_evidence.evidence_summary(rows, eligible_count=4)
    assert summary["fresh"] == 1
    assert summary["cached"] == 1
    assert summary["stale"] == 1
    assert summary["known"] == 2
    assert summary["coverage_percent"] == 50.0


def test_catalog_probe_priority_orders_ranked_routes() -> None:
    services = [
        v2_service("garage", backend=("172.17.0.24", 3900)),
        v2_service("garage-admin", backend=("172.17.0.24", 3903)),
        *[_service(f"background-{i}", 29000 + i, priority=20 - i) for i in range(3)],
        *[_service(f"filler-{i}", 29100 + i) for i in range(20)],
    ]

    selected = homelab_probe_policy.select_probe_subset(services, limit=12, now=0.0)

    assert homelab_probe_policy.priority_source(services) == "catalog"
    assert [item.service_id for item in selected[:3]] == ["background-2", "background-1", "background-0"]
    assert homelab_probe_policy.rotated_priority_ids(services, limit=12) == []
    assert (
        homelab_probe_policy.estimated_probe_interval_seconds(
            services[0],
            eligible_services=services,
            limit=12,
        )
        != homelab_probe_policy.HEALTH_CACHE_TTL_SEC
    )


def test_catalog_priority_overflow_rotates_highest_ranks_last() -> None:
    services = [_service(f"ranked-{i}", 29200 + i, priority=i) for i in range(12)]
    services += [_service(f"filler-{i}", 29300 + i) for i in range(4)]

    selected = homelab_probe_policy.select_probe_subset(services, limit=12, now=0.0)

    assert [item.service_id for item in selected[:10]] == [f"ranked-{i}" for i in range(10)]
    assert homelab_probe_policy.rotated_priority_ids(services, limit=12) == ["ranked-10", "ranked-11"]


def test_unranked_routes_only_rotate() -> None:
    services = [v2_service("n8n"), v2_service("garage")]

    assert homelab_probe_policy.priority_source(services) == "none"
    assert homelab_probe_policy._ranked_priorities(services) == []


@pytest.mark.parametrize("invalid", [True, -1, 1001, "1"])
def test_probe_priority_rejects_non_integer_ranks(invalid: object) -> None:
    with pytest.raises(ValueError):
        v2_service("garage", rank=invalid)


def test_catalog_coverage_is_distinct_from_rotating_probe_slots():
    source = (Path(__file__).resolve().parents[2] / "nabla/api/homelab_health.py").read_text()
    assert '"catalog_observable_service_count"' in source
    assert '"catalog_unconfigured_service_count"' in source
    assert '"internal_disabled_eligible_slots"' in source
    assert '"unsampled_current_window"' in source
    assert "catalog_ids - monitored_ids" in source


def test_curated_public_cards_exclude_private_garage_apis() -> None:
    path = Path(__file__).resolve().parents[2] / "nabla/api/homelab_health.py"
    source = path.read_text(encoding="utf-8")
    assert '"public_card_candidates": public_cards' in source
    assert '"gatus": "Gatus"' in source
    assert '"garage-webui": "Garage Web UI"' in source
    assert '"garage-admin": "Garage Admin API"' not in source


def test_cycle_estimate_includes_never_observed_priority_overflow() -> None:
    services = [_service(f"service-{index}", 22000 + index, priority=index if index < 12 else None) for index in range(28)]
    assert homelab_probe_policy.estimated_full_cycle_seconds(services, limit=12) == 270.0
    assert homelab_probe_policy.estimated_full_cycle_seconds(services[:2], limit=12) == 30.0
    assert homelab_probe_policy.estimated_full_cycle_seconds(services, limit=0) is None


def test_scope_summary_identifies_missing_evidence_without_lan_endpoints() -> None:
    candidates = [_service(f"service-{i}", 24000 + i) for i in range(3)]
    homelab_probe_evidence.reset_probe_evidence()
    try:
        summary: dict = {}
        merged = homelab_health._finalize_scope(
            "internal",
            [{"id": candidates[0].service_id, "state": "ok", "reachable": True}],
            summary,
            candidates=candidates,
            limit=12,
            enabled=True,
            checked_at="2026-11-03T20:00:00Z",
        )
        assert len(merged) == 1
        assert summary["estimated_full_cycle_seconds"] == 30.0
        assert {item["id"] for item in summary["unobserved_slots"]} == {
            "service-1",
            "service-2",
        }
        assert all("host" not in item and "port" not in item for item in summary["unobserved_slots"])
        assert summary["evidence"]["known"] == 1
    finally:
        homelab_probe_evidence.reset_probe_evidence()


def test_failed_probe_of_planned_or_disabled_service_is_expected_but_active_failure_is_not() -> None:
    """nabla-compose#700 : un échec planned/disabled est attendu ; la panne d'un service actif reste une panne."""
    disabled = _service("langfuse-web", 26000).model_copy(update={"lifecycle": "disabled"})
    planned = _service("localai-gpu", 26001).model_copy(update={"lifecycle": "planned"})
    active = _service("reactive-resume", 26002).model_copy(update={"lifecycle": "active"})
    homelab_probe_evidence.reset_probe_evidence()
    try:
        merged = homelab_health._finalize_scope(
            "internal",
            [
                {"id": disabled.service_id, "state": "fail", "reachable": False},
                {"id": planned.service_id, "state": "ok", "reachable": True},
                {"id": active.service_id, "state": "fail", "reachable": False},
            ],
            {},
            candidates=[disabled, planned, active],
            limit=12,
            enabled=True,
            checked_at="2026-12-20T09:00:00Z",
        )
        rows = {row["id"]: row for row in merged}
        # L'état observé n'est jamais réécrit ; seul le classement déclaré s'ajoute.
        assert rows["langfuse-web"]["state"] == "fail"
        assert rows["langfuse-web"]["lifecycle"] == "disabled"
        assert rows["langfuse-web"]["not_deployed"] is True
        assert rows["localai-gpu"]["not_deployed"] is False
        assert rows["reactive-resume"]["state"] == "fail"
        assert "lifecycle" not in rows["reactive-resume"]
        assert "not_deployed" not in rows["reactive-resume"]
    finally:
        homelab_probe_evidence.reset_probe_evidence()


def test_unobserved_public_slots_preserve_declared_url_without_private_backend() -> None:
    """Missing measurements must not erase the configured public target."""
    route = v2_service("public-example", "https://public-example.albandrieu.com", public=True)
    homelab_probe_evidence.reset_probe_evidence()
    try:
        summary: dict = {}
        homelab_health._finalize_scope(
            "public",
            [],
            summary,
            candidates=[route],
            limit=12,
            enabled=True,
            checked_at="2026-11-15T17:00:00Z",
        )
        slot = summary["unobserved_slots"][0]
        assert slot["id"] == route.service_id
        assert slot["url"] == route.public_https_probe_url
        assert "host" not in slot and "port" not in slot
    finally:
        homelab_probe_evidence.reset_probe_evidence()


def test_rotation_covers_every_service_whatever_the_refresh_period(monkeypatch) -> None:
    """Request-driven refreshes every 60 s must not alias with the 30 s bucket."""
    services = [_service(f"lan-{i}", 25000 + i) for i in range(100)]
    clock = {"now": 1_000.0}
    monkeypatch.setattr(homelab_probe_policy.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(homelab_probe_policy, "_rotation_cursor", {})
    seen: set[str] = set()
    for _ in range(3):  # ceil(100 / 48) refreshes, one every two clock buckets
        seen |= {service.service_id for service in homelab_probe_policy.select_probe_subset(services, limit=48)}
        clock["now"] += 60.0
    assert seen == {service.service_id for service in services}


def test_clock_window_alone_misses_services_at_a_60_second_refresh() -> None:
    """Negative control: the pinned-clock window reproduces the 16/12 starvation."""
    services = [_service(f"lan-{i}", 25000 + i) for i in range(100)]
    seen = {s.service_id for i in range(3) for s in homelab_probe_policy.select_probe_subset(services, limit=48, now=1_000.0 + 60.0 * i)}
    assert seen != {service.service_id for service in services}


def test_retained_tcp_failure_is_not_reused_after_backend_migration() -> None:
    old = _service("keycloak", 30238)
    new = old.model_copy(update={"backend_host": "172.17.0.50"})
    homelab_probe_evidence.reset_probe_evidence()
    try:

        def merge(service, rows, now):
            return homelab_probe_evidence.merge_probe_evidence(
                "internal",
                current_results=rows,
                eligible_services=[service],
                checked_at="2026-12-25T13:00:00Z",
                now=now,
            )

        failure = {
            "id": old.service_id,
            "state": "fail",
            "reachable": False,
            "host": old.backend_host,
            "port": old.backend_port,
        }
        assert merge(old, [failure], 0)[0]["state"] == "fail"
        assert merge(old, [], 1)[0]["probe_source"] == "memory"
        assert merge(new, [], 2) == []
        assert merge(new, [{**failure, "host": new.backend_host}], 3)[0]["state"] == "fail"
    finally:
        homelab_probe_evidence.reset_probe_evidence()
