"""Tests for sanitized read-only pfSense DNS posture observation."""

import asyncio

import httpx
import pytest

from nabla.api import pfsense_dns_observer
from nabla.api.pfsense_dns_observer import PfSenseDNSSettings


@pytest.fixture
def settings() -> PfSenseDNSSettings:
    return PfSenseDNSSettings(
        base_url="https://pfsense.example.test",
        api_key="test-only-key",
        verify_ssl=True,
    )


async def _security_unavailable():
    return {
        "state": "telemetry_unavailable",
        "engine": "snort",
        "mechanism": "snort2c",
    }


async def _security_clear():
    return {
        "state": "clear",
        "engine": "snort",
        "mechanism": "snort2c",
    }


@pytest.mark.asyncio
async def test_unconfigured_observer_is_unknown(monkeypatch) -> None:
    monkeypatch.delenv("PFSENSE_API_URL", raising=False)
    monkeypatch.delenv("PFSENSE_API_KEY", raising=False)
    monkeypatch.delenv("PFSENSE_POSTURE_API_URL", raising=False)
    monkeypatch.delenv("PFSENSE_POSTURE_API_KEY", raising=False)
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_ingress_block",
        _security_unavailable,
    )

    result = await pfsense_dns_observer.observe_pfsense_dns_posture()

    assert result["configured"] is False
    assert result["reachable"] is None
    assert result["policy_state"] == "unknown"
    assert result["configuration_stage"] == "missing_credentials"
    assert result["missing_variables"] == [
        "PFSENSE_API_URL",
        "PFSENSE_POSTURE_API_KEY",
    ]
    assert result["ingress_block"]["state"] == "telemetry_unavailable"
    assert isinstance(result["security_filters"], list)


@pytest.mark.asyncio
async def test_pfsense_api_key_reference_is_rejected_without_echoing_value(monkeypatch) -> None:
    monkeypatch.setenv("PFSENSE_API_URL", "https://pfsense.example.test")
    monkeypatch.setenv("PFSENSE_POSTURE_API_KEY", "TRUENAS_API_KEY")
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_ingress_block",
        _security_unavailable,
    )

    result = await pfsense_dns_observer.observe_pfsense_dns_posture()

    assert result["configured"] is False
    assert result["configuration_stage"] == "invalid_credential_reference"
    assert result["invalid_reference_variables"] == ["PFSENSE_POSTURE_API_KEY"]
    assert "TRUENAS_API_KEY" not in repr(result)


def test_dedicated_posture_credentials_ignore_generic_key(monkeypatch) -> None:
    monkeypatch.setenv("PFSENSE_API_URL", "https://pfsense.example.test")
    monkeypatch.setenv("PFSENSE_API_KEY", "narrow-security-key")
    monkeypatch.setenv("PFSENSE_POSTURE_API_KEY", "posture-read-key")

    status = pfsense_dns_observer.pfsense_api_configuration_status()
    resolved = PfSenseDNSSettings.from_environment()

    assert status["configured"] is True
    assert status["credential_mode"] == "dedicated_posture"
    assert resolved is not None
    assert resolved.api_key == "posture-read-key"


@pytest.mark.asyncio
async def test_recursive_unbound_is_independent_and_green(monkeypatch, settings) -> None:
    async def fake_get_data(_client, path: str):
        return {
            "/api/v2/system/version": {"version": "2.8.0"},
            "/api/v2/status/services": [
                {"name": "unbound", "description": "DNS Resolver", "status": "running"},
                {"name": "snort_wan", "description": "Snort IDS", "status": "running"},
                {"name": "crowdsec", "description": "CrowdSec", "status": "stopped"},
            ],
            "/api/v2/services/dns_resolver/settings": {
                "enable": True,
                "forwarding": False,
                "forward_tls_upstream": False,
                "port": 53,
            },
            "/api/v2/system/dns": {"dnsserver": ["172.17.0.24"]},
        }[path]

    monkeypatch.setattr(pfsense_dns_observer, "_get_data", fake_get_data)
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_ingress_block",
        _security_clear,
    )

    result = await pfsense_dns_observer.observe_pfsense_dns_posture(
        settings=settings,
        truenas_hosts=frozenset({"172.17.0.24"}),
    )

    assert result["policy_state"] == "ok"
    assert result["resolver"]["enabled"] is True
    assert result["resolver"]["running"] is True
    assert result["resolver"]["forwarding"] is False
    assert result["upstream"]["independent_from_truenas"] is True
    assert result["upstream"]["truenas_only"] is False

    filters = {row["id"]: row for row in result["security_filters"]}
    assert filters["firewall"]["state"] == "in_path"
    assert filters["snort"]["state"] == "running"
    assert filters["pfblockerng"]["state"] == "not_observed"
    assert filters["crowdsec"]["state"] == "stopped"
    assert result["ingress_block"]["state"] == "clear"


@pytest.mark.asyncio
async def test_independent_security_evidence_survives_posture_failure(monkeypatch, settings) -> None:
    async def fake_get_data(_client, path: str):
        if path == "/api/v2/system/version":
            request = httpx.Request("GET", "https://pfsense.example.test/api/v2/system/version")
            raise httpx.ConnectTimeout("blocked", request=request)
        return {}

    async def security_blocked():
        return {
            "state": "blocked",
            "engine": "snort",
            "mechanism": "snort2c",
            "control_path": {"mode": "out_of_band", "blind_spot": False},
        }

    monkeypatch.setattr(pfsense_dns_observer, "_get_data", fake_get_data)
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_ingress_block",
        security_blocked,
    )

    result = await pfsense_dns_observer.observe_pfsense_dns_posture(settings=settings)

    assert result["reachable"] is True
    assert result["api_evidence_state"] == "partial"
    assert result["error_stage"] == "system"
    assert result["error"] == "timeout"
    assert result["endpoint_status"]["system"] == {
        "observed": False,
        "error": "timeout",
    }
    assert result["endpoint_status"]["services"] == {"observed": True}
    assert result["ingress_block"]["state"] == "blocked"
    assert result["ingress_block"]["control_path"]["mode"] == "out_of_band"
    filters = {row["id"]: row for row in result["security_filters"]}
    assert filters["firewall"]["state"] == "blocked"
    assert filters["snort"]["state"] == "blocked"


@pytest.mark.asyncio
async def test_posture_deadline_returns_bounded_failure(monkeypatch, settings) -> None:
    async def never_completes(_settings):
        await asyncio.Event().wait()

    monkeypatch.setattr(
        pfsense_dns_observer,
        "_observe_posture_origin_bounded",
        never_completes,
    )
    monkeypatch.setattr(pfsense_dns_observer, "_PFSENSE_POSTURE_DEADLINE_SEC", 0.01)

    result = await pfsense_dns_observer._observe_posture_origin(settings)

    assert result["reachable"] is False
    assert result["transport_reachable"] is False
    assert result["api_authenticated"] is None
    assert result["error_stage"] == "deadline"
    assert result["error"] == "timeout"


@pytest.mark.asyncio
async def test_snort_filter_survives_services_timeout(monkeypatch, settings) -> None:
    async def fake_get_data(_client, path: str):
        if path == "/api/v2/status/services":
            request = httpx.Request("GET", "https://pfsense.example.test/api/v2/status/services")
            raise httpx.ReadTimeout("slow", request=request)
        return {
            "/api/v2/system/version": {"version": "2.8.0"},
            "/api/v2/services/dns_resolver/settings": {
                "enable": True,
                "forwarding": False,
            },
            "/api/v2/system/dns": {"dnsserver": []},
        }[path]

    monkeypatch.setattr(pfsense_dns_observer, "_get_data", fake_get_data)
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_ingress_block",
        _security_clear,
    )

    result = await pfsense_dns_observer.observe_pfsense_dns_posture(settings=settings)

    assert result["reachable"] is True
    assert result["error_stage"] == "services"
    assert result["error"] == "timeout"
    filters = {row["id"]: row for row in result["security_filters"]}
    assert filters["firewall"]["state"] == "in_path"
    assert filters["snort"]["state"] == "clear"


@pytest.mark.asyncio
async def test_forwarding_only_to_truenas_is_warning(monkeypatch, settings) -> None:
    async def fake_get_data(_client, path: str):
        return {
            "/api/v2/system/version": {"version": "2.8.0"},
            "/api/v2/status/services": [{"service": "unbound", "running": True}],
            "/api/v2/services/dns_resolver/settings": {
                "enable": True,
                "forwarding": True,
                "forward_tls_upstream": False,
                "port": "53",
            },
            "/api/v2/system/dns": {"dnsserver": ["172.17.0.24"]},
        }[path]

    monkeypatch.setattr(pfsense_dns_observer, "_get_data", fake_get_data)
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_ingress_block",
        _security_unavailable,
    )

    result = await pfsense_dns_observer.observe_pfsense_dns_posture(
        settings=settings,
        truenas_hosts=frozenset({"172.17.0.24"}),
    )

    assert result["policy_state"] == "warn"
    assert result["upstream"]["independent_from_truenas"] is False
    assert result["upstream"]["truenas_only"] is True
    assert "TrueNAS" in result["reason"]


@pytest.mark.asyncio
async def test_stopped_unbound_is_failure(monkeypatch, settings) -> None:
    async def fake_get_data(_client, path: str):
        return {
            "/api/v2/system/version": {"version": "2.8.0"},
            "/api/v2/status/services": [{"name": "unbound", "status": "stopped"}],
            "/api/v2/services/dns_resolver/settings": {
                "enable": True,
                "forwarding": False,
            },
            "/api/v2/system/dns": {"dnsserver": []},
        }[path]

    monkeypatch.setattr(pfsense_dns_observer, "_get_data", fake_get_data)
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_ingress_block",
        _security_unavailable,
    )

    result = await pfsense_dns_observer.observe_pfsense_dns_posture(settings=settings)

    assert result["policy_state"] == "fail"
    assert result["resolver"]["running"] is False


def test_posture_probe_budget_and_failure_backoff_are_bounded() -> None:
    assert pfsense_dns_observer._PFSENSE_CONNECT_TIMEOUT_SEC == 2.0
    assert pfsense_dns_observer._PFSENSE_READ_TIMEOUT_SEC == 4.0
    assert pfsense_dns_observer._PFSENSE_POSTURE_DEADLINE_SEC == 8.0
    assert pfsense_dns_observer._PFSENSE_SLOW_PREFLIGHT_SEC == 2.5
    assert pfsense_dns_observer._PFSENSE_MAX_CONCURRENCY == 2
    assert pfsense_dns_observer._PFSENSE_POSTURE_CACHE_POLICY.failure_ttl == 120.0


def test_http_errors_are_redacted() -> None:
    request = httpx.Request("GET", "https://172.17.0.1/api/v2/system/version")
    response = httpx.Response(403, request=request)
    error = httpx.HTTPStatusError("forbidden", request=request, response=response)

    assert pfsense_dns_observer._safe_error(error) == "HTTP 403"


@pytest.mark.asyncio
async def test_posture_401_preserves_transport_reachability(
    monkeypatch,
    settings,
) -> None:
    calls: list[str] = []
    metric_events: list[dict[str, object]] = []
    protective_skips: list[str] = []

    async def rejected(_client, path: str):
        calls.append(path)
        request = httpx.Request("GET", f"https://pfsense.example.test{path}")
        response = httpx.Response(401, request=request)
        raise httpx.HTTPStatusError(
            "unauthorized",
            request=request,
            response=response,
        )

    monkeypatch.setattr(pfsense_dns_observer, "_get_data", rejected)
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_preflight_duration",
        lambda **event: metric_events.append(event),
    )
    monkeypatch.setattr(
        pfsense_dns_observer,
        "record_pfsense_protective_skip",
        protective_skips.append,
    )

    result = await pfsense_dns_observer._observe_posture_origin(settings)

    assert calls == ["/api/v2/system/version"]
    assert metric_events[0]["outcome"] == "auth_rejected"
    assert protective_skips == ["authentication_failure"]
    assert result["reachable"] is False
    assert result["transport_reachable"] is True
    assert result["api_authenticated"] is False
    assert result["api_evidence_state"] == "authentication_failed"
    assert result["auth_fail_fast"] is True
    assert result["error"] == "HTTP 401"
    assert result["endpoint_status"]["system"]["http_status"] == 401
    assert result["endpoint_status"]["services"] == {
        "observed": False,
        "error": "skipped_after_authentication_failure",
    }


@pytest.mark.asyncio
async def test_posture_401_keeps_firewall_path_warning(
    monkeypatch,
    settings,
) -> None:
    calls: list[str] = []

    async def rejected(_client, path: str):
        calls.append(path)
        request = httpx.Request("GET", f"https://pfsense.example.test{path}")
        response = httpx.Response(401, request=request)
        raise httpx.HTTPStatusError(
            "unauthorized",
            request=request,
            response=response,
        )

    monkeypatch.setattr(pfsense_dns_observer, "_get_data", rejected)
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_ingress_block",
        _security_unavailable,
    )

    result = await pfsense_dns_observer.observe_pfsense_dns_posture(
        settings=settings,
    )

    assert calls == ["/api/v2/system/version"]
    assert result["api_authenticated"] is False
    filters = {row["id"]: row for row in result["security_filters"]}
    assert filters["firewall"]["state"] == "warn"
    assert "authentication failed" in filters["firewall"]["detail"]


@pytest.mark.asyncio
async def test_authenticated_pfsense_probes_can_be_disabled_for_cloud(
    monkeypatch,
) -> None:
    monkeypatch.setenv("PFSENSE_AUTHENTICATED_PROBES_ENABLED", "false")
    monkeypatch.setenv("PFSENSE_POSTURE_API_KEY", "must-not-be-used")
    monkeypatch.setenv("PFSENSE_SECURITY_API_KEY", "must-not-be-used")

    async def forbidden(*_args, **_kwargs):
        raise AssertionError("authenticated pfSense probe must not run")

    monkeypatch.setattr(
        pfsense_dns_observer,
        "_cached_posture",
        forbidden,
    )
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_ingress_block",
        forbidden,
    )

    result = await pfsense_dns_observer.observe_pfsense_dns_posture()

    assert result["authenticated_probes_enabled"] is False
    assert result["observation_mode"] == "transport_only"
    assert result["api_evidence_state"] == "disabled"
    assert result["api_authenticated"] is None
    assert result["ingress_block"]["state"] == "telemetry_disabled"


@pytest.mark.asyncio
async def test_slow_preflight_skips_deep_posture_fanout(
    monkeypatch,
    settings,
) -> None:
    calls: list[str] = []
    metric_events: list[dict[str, object]] = []
    protective_skips: list[str] = []
    request_starts: list[str] = []
    request_finishes: list[str] = []
    perf_values = iter((100.0, 103.1))

    async def fake_get_data(_client, path: str):
        calls.append(path)
        return {"version": "26.07"}

    monkeypatch.setattr(pfsense_dns_observer, "_get_data", fake_get_data)
    monkeypatch.setattr(
        pfsense_dns_observer.time,
        "perf_counter",
        lambda: next(perf_values),
    )
    monkeypatch.setattr(
        pfsense_dns_observer,
        "observe_pfsense_preflight_duration",
        lambda **event: metric_events.append(event),
    )
    monkeypatch.setattr(
        pfsense_dns_observer,
        "record_pfsense_protective_skip",
        protective_skips.append,
    )
    monkeypatch.setattr(
        pfsense_dns_observer,
        "pfsense_api_request_started",
        request_starts.append,
    )
    monkeypatch.setattr(
        pfsense_dns_observer,
        "pfsense_api_request_finished",
        request_finishes.append,
    )

    result = await pfsense_dns_observer._observe_posture_origin_bounded(settings)

    assert calls == ["/api/v2/system/version"]
    assert request_starts == ["preflight"]
    assert request_finishes == ["preflight"]
    assert metric_events[0]["outcome"] == "success"
    assert metric_events[0]["duration_seconds"] == pytest.approx(3.1)
    assert protective_skips == ["slow_preflight"]
    assert result["reachable"] is True
    assert result["transport_reachable"] is True
    assert result["api_authenticated"] is True
    assert result["api_evidence_state"] == "partial"
    assert result["control_plane_state"] == "slow"
    assert result["control_plane_elapsed_ms"] == 3100
    assert result["deep_probe_skipped"] is True
    assert result["endpoint_status"]["system"] == {
        "observed": True,
        "elapsed_ms": 3100,
    }
    assert result["endpoint_status"]["services"] == {
        "observed": False,
        "error": "skipped_after_slow_preflight",
    }


@pytest.mark.asyncio
async def test_fast_preflight_exposes_elapsed_without_skipping(
    monkeypatch,
    settings,
) -> None:
    calls: list[str] = []
    request_starts: list[str] = []
    request_finishes: list[str] = []
    perf_values = iter((100.0, 100.8))

    async def fake_get_data(_client, path: str):
        calls.append(path)
        return {
            "/api/v2/system/version": {"version": "26.07"},
            "/api/v2/status/services": [],
            "/api/v2/services/dns_resolver/settings": {},
            "/api/v2/system/dns": {"dnsserver": []},
        }[path]

    monkeypatch.setattr(pfsense_dns_observer, "_get_data", fake_get_data)
    monkeypatch.setattr(
        pfsense_dns_observer.time,
        "perf_counter",
        lambda: next(perf_values),
    )
    monkeypatch.setattr(
        pfsense_dns_observer,
        "pfsense_api_request_started",
        request_starts.append,
    )
    monkeypatch.setattr(
        pfsense_dns_observer,
        "pfsense_api_request_finished",
        request_finishes.append,
    )

    result = await pfsense_dns_observer._observe_posture_origin_bounded(settings)

    assert request_starts.count("preflight") == 1
    assert request_starts.count("deep") == 3
    assert request_finishes.count("preflight") == 1
    assert request_finishes.count("deep") == 3
    assert set(calls) == {
        "/api/v2/system/version",
        "/api/v2/status/services",
        "/api/v2/services/dns_resolver/settings",
        "/api/v2/system/dns",
    }
    assert result["control_plane_state"] == "ok"
    assert result["control_plane_elapsed_ms"] == 800
    assert result["deep_probe_skipped"] is False
    assert result["endpoint_status"]["system"]["elapsed_ms"] == 800


@pytest.mark.asyncio
async def test_posture_http_requests_get_distinct_correlation_ids(
    caplog,
) -> None:
    seen_headers: list[dict[str, str]] = []
    caplog.set_level("DEBUG", logger=pfsense_dns_observer.__name__)

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {"data": {"version": "26.07"}}

    class FakeClient:
        async def get(
            self,
            _path: str,
            *,
            headers: dict[str, str],
        ) -> FakeResponse:
            seen_headers.append(headers)
            return FakeResponse()

    client = FakeClient()
    first = await pfsense_dns_observer._get_data(
        client,  # type: ignore[arg-type]
        "/api/v2/system/version",
    )
    second = await pfsense_dns_observer._get_data(
        client,  # type: ignore[arg-type]
        "/api/v2/system/version",
    )

    assert first == {"version": "26.07"}
    assert second == {"version": "26.07"}
    assert len(seen_headers) == 2
    assert seen_headers[0]["Nabla-Probe-Request-ID"] != seen_headers[1]["Nabla-Probe-Request-ID"]
    assert all("X-API-Key" not in headers for headers in seen_headers)
    assert seen_headers[0]["Nabla-Probe-Request-ID"] in caplog.text
    assert seen_headers[1]["Nabla-Probe-Request-ID"] in caplog.text
    assert "test-only-key" not in caplog.text
    assert "X-API-Key" not in caplog.text


@pytest.mark.asyncio
async def test_deep_posture_fanout_never_exceeds_configured_concurrency(
    monkeypatch,
) -> None:
    active = 0
    peak = 0

    async def measured(_client, path: str, *, phase: str):
        nonlocal active, peak
        assert phase == "deep"
        active += 1
        peak = max(peak, active)
        try:
            await asyncio.sleep(0.01)
            return {"path": path}
        finally:
            active -= 1

    monkeypatch.setattr(
        pfsense_dns_observer,
        "_measured_get_data",
        measured,
    )
    paths = {f"probe_{index}": f"/probe/{index}" for index in range(6)}

    result = await pfsense_dns_observer._bounded_observations(
        None,  # type: ignore[arg-type]
        paths,
    )

    assert peak == pfsense_dns_observer._PFSENSE_MAX_CONCURRENCY == 2
    assert set(result) == set(paths)
    assert active == 0


@pytest.fixture(autouse=True)
def _legacy_pfsense_edge(monkeypatch):
    # Ces tests couvrent le chemin pfSense historique ; la Freebox est désormais le défaut.
    monkeypatch.setenv("NETWORK_EDGE_PROVIDER", "pfsense")
