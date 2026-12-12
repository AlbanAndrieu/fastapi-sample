"""Un seul classifieur d'erreurs HTTP pour toutes les sondes."""

import ssl

import httpx
import pytest

from nabla.api import pfsense_security_observer, platform_health_diagnostics
from nabla.api.health_http_errors import http_error_kind, http_probe_error_kind

_REQUEST = httpx.Request("GET", "https://example.invalid/")


@pytest.mark.parametrize(
    ("exc", "kind"),
    [
        (httpx.ConnectTimeout("x"), "connect_timeout"),
        (httpx.ReadTimeout("x"), "read_timeout"),
        (httpx.PoolTimeout("x"), "pool_timeout"),
        (httpx.WriteTimeout("x"), "timeout"),
        (httpx.ProxyError("x"), "proxy_error"),
        (httpx.ConnectError("[Errno -2] Name or service not known"), "dns_error"),
        (httpx.ConnectError("certificate verify failed"), "tls_error"),
        (ssl.SSLError("boom"), "tls_error"),
        (httpx.ConnectError("refused"), "connect_error"),
        (httpx.RemoteProtocolError("x"), "http_error"),
        (OSError("x"), "os_error"),
        (ValueError("x"), "unknown_error"),
    ],
)
def test_every_caller_shares_one_vocabulary(exc, kind):
    assert http_error_kind(exc) == kind
    assert http_probe_error_kind(exc) == kind
    assert platform_health_diagnostics.http_error_kind(exc) == kind


def test_status_code_kinds_are_opt_in():
    exc = httpx.HTTPStatusError("x", request=_REQUEST, response=httpx.Response(503, request=_REQUEST))
    assert http_error_kind(exc) == "http_error"
    assert http_error_kind(exc, status_code_kinds=True) == "http_503"
    assert pfsense_security_observer._error_kind(exc) == "http_503"


def test_dns_failures_are_a_connect_stage():
    assert platform_health_diagnostics.pfsense_failure_stage("dns_error") == "connect"
    assert pfsense_security_observer._failure_stage("dns_error") == "connect"
