"""Offline HTTP transport contracts; no sockets, model calls or credentials."""

import importlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    transport_module = importlib.import_module("model_eval_http")

ORIGIN = "http://192.0.2.1:4000"
HEADERS = {"Authorization": "Bearer fixture"}


def mock_client(handler):
    real_client = httpx.Client

    def factory(**kwargs):
        assert kwargs["trust_env"] is False
        assert kwargs["follow_redirects"] is False
        assert kwargs["timeout"] == 2
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    return patch.object(transport_module.httpx, "Client", side_effect=factory)


def test_json_post_and_headers():
    def handle(request):
        assert request.url == httpx.URL(ORIGIN + "/v1/chat/completions")
        assert request.method == "POST"
        assert request.headers["authorization"] == "Bearer fixture"
        assert request.headers["accept-encoding"] == "identity"
        assert json.loads(request.content) == {"model": "fixture"}
        return httpx.Response(200, stream=httpx.ByteStream(b'{"ok": true}'))

    with mock_client(handle):
        assert transport_module.request_json(ORIGIN, "/v1/chat/completions", headers=HEADERS, payload={"model": "fixture"}, timeout=2) == (200, {"ok": True})


@pytest.mark.parametrize("status", [302, 401, 403, 429, 503])
def test_error_body_discarded_no_redirect(status):
    seen = []

    def handle(request):
        seen.append(request.url)
        return httpx.Response(status, headers={"Location": "https://example.invalid/"}, stream=httpx.ByteStream(b"private fixture"))

    with mock_client(handle):
        assert transport_module.request_json(ORIGIN, "/key/info", headers=HEADERS, timeout=2) == (status, {})
    assert seen == [httpx.URL(ORIGIN + "/key/info")]


@pytest.mark.parametrize("path", ["//example.invalid", "/\\example.invalid", "/x#fragment", "https://example.invalid", "/x\n"])
def test_invalid_destination_before_network(path):
    with patch.object(transport_module.httpx, "Client") as client, pytest.raises(ValueError):
        transport_module.request_json(ORIGIN, path, headers=HEADERS, timeout=2)
    client.assert_not_called()


@pytest.mark.parametrize(
    ("body", "headers"),
    [
        (b"x" * 65537, {}),
        (b"[]", {}),
        (b"not json", {}),
        (b"{}", {"Content-Encoding": "gzip"}),
    ],
)
def test_invalid_success_response(body, headers):
    with mock_client(lambda request: httpx.Response(200, headers=headers, stream=httpx.ByteStream(body))), pytest.raises(ValueError):
        transport_module.request_json(ORIGIN, "/key/info", headers=HEADERS, timeout=2)


def test_network_error_remains_sanitized_oserror():
    def handle(request):
        raise httpx.ConnectError("private fixture", request=request)

    with mock_client(handle), pytest.raises(OSError, match="private API transport unavailable") as error:
        transport_module.request_json(ORIGIN, "/key/info", headers=HEADERS, timeout=2)
    assert str(error.value) == "private API transport unavailable"
