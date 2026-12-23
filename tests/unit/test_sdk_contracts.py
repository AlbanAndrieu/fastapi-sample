"""Exercise third-party SDKs for real: mocked constructors hid two broken major upgrades.

MCP 2.x and Unleash 7.x changed their call signatures; every outbound MCP call
and any configured Unleash client raised before reaching the network.
"""

from __future__ import annotations

import json
import socket
import sys
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
import uvicorn
from fastapi import Depends, FastAPI
from fastmcp import FastMCP
from starlette.testclient import TestClient

from nabla import feature_flags
from nabla.api.auth.jwt_tokens import create_access_token, decode_jwt
from nabla.api.notes import notes_handler
from nabla.api.users.users import validate_is_authenticated
from nabla.config_settings import McpServerConfig
from nabla.mcp import client as mcp_client

_STDIO_SERVER = """
from fastmcp import FastMCP
server = FastMCP("fixture")
@server.tool
def add(a: int, b: int) -> int:
    return a + b
server.run()
"""


@pytest.fixture
def mcp_http_url() -> Iterator[str]:
    server = FastMCP("fixture")

    @server.tool
    def add(a: int, b: int) -> int:
        return a + b

    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
        runner = uvicorn.Server(uvicorn.Config(server.http_app(), log_level="error"))
        thread = threading.Thread(target=runner.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        deadline = time.monotonic() + 15
        while not runner.started and time.monotonic() < deadline:
            time.sleep(0.02)
        yield f"http://127.0.0.1:{port}/mcp"
        runner.should_exit = True
        thread.join(timeout=10)


async def _add_over(config: McpServerConfig, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mcp_client, "get_settings", lambda: SimpleNamespace(mcp_clients=[config]))
    assert [tool["name"] for tool in await mcp_client.list_mcp_tools_for_server(config.name)] == ["add"]
    result = await mcp_client.mcp_call_tool(config.name, "add", {"a": 1, "b": 2})
    assert result["content"][0]["text"] == "3"


@pytest.mark.asyncio
async def test_mcp_streamable_http_call_reaches_a_real_server(mcp_http_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    await _add_over(McpServerConfig(name="http", transport="streamable-http", url=mcp_http_url), monkeypatch)


@pytest.mark.asyncio
async def test_mcp_stdio_call_reaches_a_real_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = tmp_path / "server.py"
    script.write_text(_STDIO_SERVER, encoding="utf-8")
    await _add_over(McpServerConfig(name="stdio", transport="stdio", command=sys.executable, args=[str(script)]), monkeypatch)


def test_unleash_client_fetches_flags_with_the_instance_id(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str | None] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen.append(self.headers.get("UNLEASH-INSTANCEID"))
            body = json.dumps({"version": 1, "features": [{"name": "demo", "enabled": True, "strategies": [{"name": "default"}]}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            self.send_response(202)
            self.end_headers()

        def log_message(self, *_args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("UNLEASH_API_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("UNLEASH_INSTANCE_ID", "fixture-instance")
    monkeypatch.setenv("UNLEASH_DISABLE_METRICS", "true")
    feature_flags.get_unleash_client.cache_clear()
    try:
        client = feature_flags.get_unleash_client()
        try:
            assert client.is_enabled("demo") is True
            assert client.is_enabled("absent") is False
        finally:
            client.destroy()
    finally:
        feature_flags.get_unleash_client.cache_clear()
        server.shutdown()
        server.server_close()
    assert seen[0] == "fixture-instance"


@pytest.mark.parametrize("verify", [False, "/etc/fixture-ca.pem"])
def test_unleash_tls_policy_wins_over_the_environment(monkeypatch: pytest.MonkeyPatch, verify: bool | str) -> None:
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", "/etc/other-ca.pem")
    session = feature_flags._VerifiedSession(verify)
    assert session.merge_environment_settings("https://flags.fixture.test", {}, None, None, None)["verify"] == verify


def test_access_token_round_trip() -> None:
    assert decode_jwt(create_access_token({"sub": "fixture"}))["sub"] == "fixture"


def test_user_route_dependency_authenticates_the_caller() -> None:
    """``current_user`` used to be read from the query string instead of a credential."""
    app = FastAPI()

    @app.get("/x", dependencies=[Depends(validate_is_authenticated)])
    def protected() -> dict[str, bool]:
        return {"ok": True}

    client = TestClient(app)
    assert client.get("/x").status_code == 401
    assert client.get("/x", params={"current_user": "anyone"}).status_code == 401


@pytest.mark.asyncio
async def test_email_note_is_handled() -> None:
    await notes_handler.handle_note({"type": "email", "prompt": {"to": ["owner@example.com"], "subject": "hi"}})
