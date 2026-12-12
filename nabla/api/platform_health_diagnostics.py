"""Sanitized transport diagnostics shared by optional platform probes."""

from __future__ import annotations

from datetime import UTC, datetime
from nabla.api.health_http_errors import http_error_kind as shared_http_error_kind


def utc_now() -> str:
    """Return an RFC 3339 UTC timestamp for successful observations."""
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def short_error(exc: BaseException) -> str:
    """Bound external transport errors before exposing them in health payloads."""
    message = str(exc).strip() or exc.__class__.__name__
    return message[:240]


http_error_kind = shared_http_error_kind


def pfsense_failure_stage(error_kind: str) -> str:
    """Map a sanitized transport class to the pfSense diagnostic stage."""
    if error_kind in {"connect_timeout", "connect_error", "dns_error", "tls_error", "os_error"}:
        return "connect"
    if error_kind == "pool_timeout":
        return "client_pool"
    if error_kind == "read_timeout":
        return "response"
    return "request"
