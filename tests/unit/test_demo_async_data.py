"""/async-data: URL amont formatée et panne amont en 503, jamais 500."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from nabla.api.demo import integration


class _FakeResponse:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def raise_for_status(self) -> None:
        return None

    async def json(self):
        return {"ok": True}


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(integration.router)
    return TestClient(app, raise_server_exceptions=False)


def test_async_data_calls_the_formatted_upstream_url(monkeypatch) -> None:
    seen: list[str] = []

    def fake_get(self, url, *args, **kwargs):
        seen.append(url)
        return _FakeResponse()

    monkeypatch.setattr(integration, "HTTP_BIN_URL", "https://bin.example.test")
    monkeypatch.setattr(integration.aiohttp.ClientSession, "get", fake_get)

    response = _client().get("/async-data")

    assert response.status_code == 200
    assert seen == ["https://bin.example.test/delay/1"]


def test_async_data_upstream_failure_is_503_without_debug_text(monkeypatch) -> None:
    monkeypatch.setattr(integration, "HTTP_BIN_URL", "http://127.0.0.1:9")

    response = _client().get("/async-data")

    assert response.status_code == 503
    assert response.json() == {"detail": "Upstream demo service unavailable"}
    assert "Internal" not in response.text
