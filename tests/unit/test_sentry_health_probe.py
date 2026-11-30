"""Regression tests for Sentry health target selection and edge-aware probing."""

from nabla.api import integration_health
from nabla.utils import sentry_config


def test_local_sentry_outage_is_not_masked_by_cloud_fallback(monkeypatch) -> None:
    local_dsn = "http://local-public@172.17.0.24:9005/2"
    monkeypatch.setenv("SENTRY_LOCAL_DSN", local_dsn)
    monkeypatch.setenv("SENTRY_DSN", "https://cloud-public@example.ingest.sentry.io/42")
    monkeypatch.setattr(sentry_config, "_homelab_dsn_allowed", lambda _env, _cloud: True)
    observed: list[str] = []

    def reachable(dsn: str) -> bool:
        observed.append(dsn)
        return False

    monkeypatch.setattr(integration_health, "sentry_dsn_is_reachable", reachable)

    result = integration_health.probe_sentry_reachable()

    assert result == {
        "reachable": False,
        "target": "local",
        "probe": "dsn_socket",
        "destination": {"scheme": "http", "host": "172.17.0.24", "port": 9005},
    }
    assert observed == [local_dsn]


def test_sentry_health_is_skipped_without_explicit_health_target(monkeypatch) -> None:
    monkeypatch.delenv("SENTRY_LOCAL_DSN", raising=False)
    monkeypatch.delenv("SENTRY_DSN", raising=False)

    result = integration_health.probe_sentry_reachable()

    assert result["reachable"] is None
    assert result["skipped"] is True


def test_fastapi_cloud_reports_sentry_saas_not_the_homelab_dsn() -> None:
    env = {
        "SENTRY_LOCAL_DSN": "https://local@sentry.albandrieu.com/2",
        "SENTRY_DSN": "https://cloud@o1.ingest.sentry.io/42",
    }

    assert sentry_config.select_sentry_health_dsn(env, cloud_runtime=True) == (env["SENTRY_DSN"], "cloud")
    assert sentry_config.select_sentry_health_dsn(env, cloud_runtime=False) == (env["SENTRY_LOCAL_DSN"], "local")
    # Delivery never even tries the homelab DSN from Cloud.
    assert sentry_config.select_sentry_dsn(env, cloud_runtime=True) == (env["SENTRY_DSN"], "cloud")


def test_sentry_saas_handshake_is_up_without_edge_probe(monkeypatch) -> None:
    monkeypatch.setenv("SENTRY_DSN", "https://cloud@o1.ingest.sentry.io/42")
    monkeypatch.setattr(sentry_config, "_homelab_dsn_allowed", lambda _env, _cloud: False)
    monkeypatch.setattr(integration_health, "sentry_dsn_is_reachable", lambda _dsn: True)

    async def no_edge_probe(_url: str) -> dict:
        raise AssertionError("Sentry SaaS is not behind the homelab edge")

    monkeypatch.setattr(integration_health, "_probe_http_edge_evidence", no_edge_probe)

    result = integration_health.probe_sentry_reachable()

    assert result["reachable"] is True
    assert result["target"] == "cloud"


def test_self_hosted_sentry_uses_shared_edge_probe_on_health_path(monkeypatch) -> None:
    monkeypatch.setenv("SENTRY_LOCAL_DSN", "https://public@sentry.albandrieu.com/2")
    monkeypatch.setattr(sentry_config, "_homelab_dsn_allowed", lambda _env, _cloud: True)
    monkeypatch.setattr(integration_health, "sentry_dsn_is_reachable", lambda _dsn: True)
    urls: list[str] = []

    async def edge(url: str) -> dict:
        urls.append(url)
        return {
            "cloudflare_http_evidence": True,
            "anonymous_initial_http_status": 302,
            "cloudflare_service_auth_attempted": True,
            "cloudflare_service_token_configured": True,
            "authenticated_http_status": 502,
            "origin_reached": True,
        }

    monkeypatch.setattr(integration_health, "_probe_http_edge_evidence", edge)

    result = integration_health.probe_sentry_reachable()

    assert urls == ["https://sentry.albandrieu.com/_health/"]
    assert result["probe"] == "http_health"
    assert result["probe_auth_mode"] == "cloudflare_service_token"
    assert result["reachable"] is False
    assert result["http_status"] == 502


def test_sentry_edge_evidence_mapping() -> None:
    to_health = integration_health.sentry_health_from_edge_evidence

    assert to_health({"anonymous_initial_http_status": 200, "origin_reached": True})["reachable"] is True
    # Access blocked and no usable token: unknown, never UP or DOWN.
    blocked = to_health({"anonymous_initial_http_status": 302, "origin_reached": False, "cloudflare_service_token_configured": False})
    assert blocked["reachable"] is None
    assert "Service Token not configured" in blocked["warning"]
    # Transport failure after a successful socket: DOWN.
    assert to_health({"cloudflare_http_evidence": False})["reachable"] is False
