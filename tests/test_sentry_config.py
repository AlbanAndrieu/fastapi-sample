"""Tests for local-first, Logfire-aware Sentry configuration."""

from unittest.mock import MagicMock, Mock

import pytest
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration

from nabla.utils import sentry_config


def test_sentry_can_be_explicitly_disabled(monkeypatch) -> None:
    select_dsn = Mock()
    monkeypatch.setattr(sentry_config, "select_sentry_dsn", select_dsn)

    assert sentry_config.configure_sentry({"SENTRY_ENABLED": "false"}) is False
    select_dsn.assert_not_called()


@pytest.fixture
def clean_runtime(monkeypatch):
    """No deployment marker, whatever the machine running the tests exports."""
    from nabla.api import runtime_environment  # noqa: PLC0415

    for name in (
        *runtime_environment._KNOWN_PAAS_ENV_MARKERS,
        *runtime_environment._FASTAPI_CLOUD_ENV_MARKERS,
        "FASTAPI_ENV",
        "FASTAPI_RUNTIME_MODE",
        "SICKZ_NETWORK_LABEL",
    ):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("FASTAPI_RUNTIME_MODE", "homelab"),
        ("FASTAPICLOUD_DEPLOYMENT_ID", "deployment"),
        ("KUBERNETES_SERVICE_HOST", "10.0.0.1"),
    ],
)
def test_deployed_runtimes_keep_the_default_cloud_dsn(clean_runtime, name, value) -> None:
    clean_runtime.setenv(name, value)

    assert sentry_config.select_sentry_dsn({}) == (sentry_config.DEFAULT_SENTRY_DSN, "cloud")


def test_deployed_runtime_can_blank_the_default_dsn(clean_runtime) -> None:
    clean_runtime.setenv("FASTAPI_RUNTIME_MODE", "homelab")

    assert sentry_config.select_sentry_dsn({"SENTRY_DSN": ""}) == ("", "disabled")


def test_local_runtime_sends_nothing_without_an_explicit_dsn(clean_runtime) -> None:
    init = Mock()
    clean_runtime.setattr(sentry_sdk, "init", init)

    assert sentry_config.configure_sentry({"SENTRY_ENABLED": "true"}) is False
    init.assert_not_called()


def test_health_target_keeps_configured_local_sentry_even_when_runtime_would_fallback() -> None:
    local_dsn = "http://self-hosted-public@172.17.0.24:9005/2"
    cloud_dsn = "https://cloud-public@example.ingest.sentry.io/42"

    assert sentry_config.select_sentry_health_dsn(
        {
            "SENTRY_LOCAL_DSN": local_dsn,
            "SENTRY_DSN": cloud_dsn,
        },
    ) == (local_dsn, "local")


def test_health_target_does_not_use_implicit_default_cloud_dsn() -> None:
    assert sentry_config.select_sentry_health_dsn({}) == ("", "disabled")


def test_selects_reachable_local_sentry(monkeypatch) -> None:
    monkeypatch.setattr(sentry_config, "sentry_dsn_is_reachable", lambda _dsn: True)

    local_dsn = "http://self-hosted-public@172.17.0.24:9005/2"
    dsn, target = sentry_config.select_sentry_dsn(
        {
            "SENTRY_LOCAL_DSN": local_dsn,
            "SENTRY_DSN": "https://cloud-public@example.ingest.sentry.io/42",
        },
    )

    assert dsn == local_dsn
    assert target == "local"


def test_https_sentry_reachability_requires_tls12_or_newer(monkeypatch) -> None:
    connection = MagicMock()
    connection.__enter__.return_value = connection
    tls_socket = MagicMock()
    tls_socket.__enter__.return_value = tls_socket
    context = Mock()
    context.wrap_socket.return_value = tls_socket
    create_connection = Mock(return_value=connection)
    monkeypatch.setattr(sentry_config.socket, "create_connection", create_connection)
    monkeypatch.setattr(sentry_config.ssl, "create_default_context", lambda: context)

    assert sentry_config.sentry_dsn_is_reachable(
        "https://public@sentry.example.test:9005/2",
    )
    create_connection.assert_called_once_with(("sentry.example.test", 9005), timeout=0.25)
    assert context.minimum_version == sentry_config.ssl.TLSVersion.TLSv1_2
    context.wrap_socket.assert_called_once_with(
        connection,
        server_hostname="sentry.example.test",
    )


def test_https_sentry_reachability_rejects_plain_http_listener(monkeypatch) -> None:
    connection = MagicMock()
    connection.__enter__.return_value = connection
    context = Mock()
    context.wrap_socket.side_effect = sentry_config.ssl.SSLError(
        1,
        "wrong version number",
    )
    monkeypatch.setattr(
        sentry_config.socket,
        "create_connection",
        Mock(return_value=connection),
    )
    monkeypatch.setattr(sentry_config.ssl, "create_default_context", lambda: context)

    assert not sentry_config.sentry_dsn_is_reachable(
        "https://public@172.17.0.24:9005/2",
    )


def test_sentry_destination_never_exposes_public_key() -> None:
    destination = sentry_config.sentry_destination(
        "https://public-secret@example.ingest.sentry.io/42",
        "cloud",
    )

    assert destination == {
        "target": "cloud",
        "configured": True,
        "valid": True,
        "scheme": "https",
        "host": "example.ingest.sentry.io",
        "port": 443,
        "project_id": "42",
    }
    assert "public-secret" not in repr(destination)


def test_does_not_derive_self_hosted_credentials_from_cloud_dsn(monkeypatch) -> None:
    reachable = Mock(return_value=True)
    monkeypatch.setattr(sentry_config, "sentry_dsn_is_reachable", reachable)
    cloud_dsn = "https://cloud-public@example.ingest.sentry.io/42"

    assert sentry_config.select_sentry_dsn({"SENTRY_DSN": cloud_dsn}) == (
        cloud_dsn,
        "cloud",
    )
    reachable.assert_not_called()


def test_falls_back_to_cloud_sentry(monkeypatch) -> None:
    monkeypatch.setattr(sentry_config, "sentry_dsn_is_reachable", lambda _dsn: False)
    cloud_dsn = "https://public@example.ingest.sentry.io/42"

    assert sentry_config.select_sentry_dsn({"SENTRY_DSN": cloud_dsn}) == (
        cloud_dsn,
        "cloud",
    )


def test_logfire_disables_sentry_logs_traces_and_profiles(monkeypatch) -> None:
    init = Mock()
    monkeypatch.setattr(
        sentry_config,
        "select_sentry_dsn",
        lambda _env: ("https://public@example.com/1", "cloud"),
    )
    monkeypatch.setattr(sentry_config, "_integrations", lambda **_kwargs: [])
    monkeypatch.setattr(sentry_sdk, "init", init)

    assert sentry_config.configure_sentry(
        {
            "SENTRY_DSN": "https://public@example.com/1",
            "LOGFIRE_ENABLED": "true",
            "LOGFIRE_TOKEN": "token",
        },
    )

    kwargs = init.call_args.kwargs
    assert kwargs["enable_logs"] is False
    assert kwargs["traces_sample_rate"] is None
    assert kwargs["profiles_sample_rate"] == 0.0
    assert kwargs["send_default_pii"] is False


@pytest.mark.parametrize("enabled", [None, "unexpected"])
def test_sentry_uses_logfire_startup_activation_contract(
    monkeypatch,
    enabled: str | None,
) -> None:
    init = Mock()
    monkeypatch.setattr(
        sentry_config,
        "select_sentry_dsn",
        lambda _env: ("https://public@example.com/1", "cloud"),
    )
    monkeypatch.setattr(sentry_config, "_integrations", lambda **_kwargs: [])
    monkeypatch.setattr(sentry_sdk, "init", init)

    env = {
        "SENTRY_DSN": "https://public@example.com/1",
        "LOGFIRE_TOKEN": "token",
    }
    if enabled is not None:
        env["LOGFIRE_ENABLED"] = enabled

    assert sentry_config.configure_sentry(env)

    kwargs = init.call_args.kwargs
    assert kwargs["enable_logs"] is False
    assert kwargs["traces_sample_rate"] is None
    assert kwargs["profiles_sample_rate"] == 0.0


def test_sentry_enables_logs_without_logfire(monkeypatch) -> None:
    init = Mock()
    monkeypatch.setattr(
        sentry_config,
        "select_sentry_dsn",
        lambda _env: ("https://public@example.com/1", "cloud"),
    )
    monkeypatch.setattr(sentry_config, "_integrations", lambda **_kwargs: [])
    monkeypatch.setattr(sentry_sdk, "init", init)

    assert sentry_config.configure_sentry({"SENTRY_DSN": "https://public@example.com/1"})

    kwargs = init.call_args.kwargs
    assert kwargs["enable_logs"] is True
    assert kwargs["traces_sample_rate"] == 0.1
    assert kwargs["profiles_sample_rate"] == 0.0
    assert kwargs["send_default_pii"] is False
    assert kwargs["sample_rate"] == 1.0
    assert kwargs["max_breadcrumbs"] == 50
    assert kwargs["shutdown_timeout"] == 2.0
    assert kwargs["auto_enabling_integrations"] is False


def test_disabled_logfire_token_does_not_disable_sentry_logs(monkeypatch) -> None:
    init = Mock()
    monkeypatch.setattr(
        sentry_config,
        "select_sentry_dsn",
        lambda _env: ("https://public@example.com/1", "cloud"),
    )
    monkeypatch.setattr(sentry_config, "_integrations", lambda **_kwargs: [])
    monkeypatch.setattr(sentry_sdk, "init", init)

    assert sentry_config.configure_sentry(
        {
            "SENTRY_DSN": "https://public@example.com/1",
            "LOGFIRE_ENABLED": "false",
            "LOGFIRE_TOKEN": "token-left-in-environment",
        },
    )

    assert init.call_args.kwargs["enable_logs"] is True
    assert init.call_args.kwargs["traces_sample_rate"] == 0.1


def test_scrubs_sensitive_fields() -> None:
    event = {
        "request": {
            "headers": {
                "Authorization": "Bearer secret",
                "accept": "application/json",
            },
            "cookies": {"token": "secret"},
        },
    }

    scrubbed = sentry_config._before_send(event, {})

    assert scrubbed["request"]["headers"]["Authorization"] == sentry_config._FILTERED_VALUE
    assert scrubbed["request"]["cookies"]["token"] == sentry_config._FILTERED_VALUE
    assert event["request"]["headers"]["Authorization"] == "Bearer secret"


def test_websocket_timeout_event_gets_diagnostic_origin_without_being_suppressed() -> None:
    event = {
        "logger": "websocket",
        "logentry": {"formatted": "Connection timed out - goodbye"},
    }

    enriched = sentry_config._before_send(event, {})

    assert enriched["tags"]["event_origin"] == "websocket-client"
    assert enriched["tags"]["transport_failure"] == "timeout"
    assert enriched["contexts"]["websocket_transport"]["failure_stage"] == "transport_timeout"
    assert event.get("tags") is None


def test_filters_technical_transactions() -> None:
    assert (
        sentry_config._before_send_transaction(
            {"request": {"url": "https://example.test/metrics?format=openmetrics"}},
            {},
        )
        is None
    )
    assert (
        sentry_config._before_send_transaction(
            {"transaction": "/healthz"},
            {},
        )
        is None
    )
    assert (
        sentry_config._before_send_transaction(
            {"request": {"url": "https://example.test/api"}},
            {},
        )
        is not None
    )


def test_core_integrations_are_explicit() -> None:
    integrations = sentry_config._integrations(include_logging=False)

    assert any(isinstance(item, FastApiIntegration) for item in integrations)
    assert any(type(item) is StarletteIntegration for item in integrations)
    assert any(isinstance(item, SqlalchemyIntegration) for item in integrations)
    assert not any(type(item).__name__ == "MCPIntegration" for item in integrations)


def test_ai_integrations_are_opt_in() -> None:
    integrations = sentry_config._integrations(include_logging=False, include_ai=True)

    assert any(type(item).__name__ == "MCPIntegration" for item in integrations)
