"""Test the API."""

from typing import Dict

import httpx
import pytest
from fastapi.testclient import TestClient

from nabla.api.demo.sensor import metrics
from server_app import app


@pytest.fixture(autouse=True)
def _dev_env(monkeypatch):
    # Les routes /test sont réservées à ENV=dev (nabla/api/dev_only.py).
    monkeypatch.setenv("ENV", "dev")


# from unittest.mock import patch


# test_app : fixture partagée de conftest (clés opérationnelles de test).


def test_pong_v1(test_app) -> None:
    """It runs and gives correct response from pong."""

    expected_status: int = 200
    expected_response: Dict[str, str] = {"ping": "pong v1!"}

    # when
    response = test_app.get("/v1/pong")

    # then
    assert response.status_code == expected_status
    assert response.json() == expected_response


def test_api_landing_page(test_app) -> None:
    """The production landing route renders without external dependencies."""
    response = test_app.get("/api")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_api_landing_page_blocks_framing_and_sniffing(test_app) -> None:
    """L'UI opérateur refuse l'inclusion en cadre (clickjacking) et le MIME sniffing."""
    headers = test_app.get("/api").headers

    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Content-Security-Policy"] == "frame-ancestors 'none'"
    assert headers["Referrer-Policy"] == "no-referrer"


def test_ping_v1(test_app) -> None:
    """It runs and gives correct response from ping."""

    expected_status: int = 200

    # QUOTES = [
    # "Strive not to be a success, but rather to be of value. - Albert Einstein",
    # "Believe you can and you're halfway there. - Theodore Roosevelt",
    # "The future belongs to those who believe in the beauty of their dreams. - Eleanor Roosevelt",
    # ]

    # when
    response = test_app.get("/v1/ping")

    # then
    assert response.status_code == expected_status
    assert response.json() is not None


def test_ping_v2(test_app) -> None:
    """It runs and gives correct response from ping."""

    expected_status: int = 200

    # when
    response = test_app.get("/v2/ping")

    # then
    assert response.status_code == expected_status
    assert response.json() == {"ping": "pong v2!"}


def test_message_hello_world_v1(test_app) -> None:
    """It runs and gives Hello World."""

    expected_status: int = 200

    # when
    response = test_app.get("/demo/message")

    # then
    assert response.status_code == expected_status
    assert response.json() == {"Hello": "World"}


def test_exception(test_app) -> None:
    """It runs and gives exception."""

    expected_status: int = 500

    # when
    response = test_app.get("/test/exception")

    # then
    assert response.status_code == expected_status
    assert response.json() == {"detail": "Got sadness"}


def test_env(test_app) -> None:
    """It runs and gives env"""

    expected_status: int = 500

    response = test_app.get("/test/env")

    assert response.status_code == expected_status
    assert response.json() == {
        "detail": "Env not available outside of Cloudflare worker",
    }


def test_invalid(test_app) -> None:
    """It runs and gives error"""

    expected_status: int = 500

    # with pytest.raises(TypeError("Invalid")):
    response = test_app.get("/test/invalid")
    assert response.status_code == expected_status
    assert response.json() == {
        "detail": "Invalid request",
    }


def test_health(test_app) -> None:
    """It runs and gives health status without depending on test order."""

    expected_status: int = 200
    requests_before = metrics.total_requests

    # when
    response = test_app.get("/health")

    # then
    assert response.status_code == expected_status
    status = response.json()
    assert status["status"] == "healthy"
    assert status["readings_count"] == 50
    assert status["active_connections"] == 0
    assert status["total_requests"] == requests_before + 1


def test_tavily_search_returns_503_without_api_key(test_app, monkeypatch, unit_ops_access) -> None:
    """Tavily route returns 503 when the API key is missing or empty."""
    monkeypatch.setenv("TAVILY_API_KEY", "")
    response = test_app.post("/v1/tavily/search", json={"query": "hello"}, headers=unit_ops_access)
    assert response.status_code == 503


def test_tavily_search_ok_when_mocked(test_app, monkeypatch, unit_ops_access) -> None:
    """Tavily route forwards the body and returns the search payload."""

    def _fake(query: str, *, search_depth: str = "advanced", max_results: int = 1) -> dict:
        return {"query": query, "results": [], "search_depth": search_depth, "max_results": max_results}

    monkeypatch.setattr("nabla.api.tavily_route.web_search", _fake)
    response = test_app.post(
        "/v1/tavily/search",
        json={"query": "hello", "search_depth": "basic"},
        headers=unit_ops_access,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "hello"
    assert body["search_depth"] == "basic"


@pytest.mark.parametrize("path", ["/v1/tavily/search", "/v1/searxng/search"])
def test_search_providers_refuse_anonymous_callers(monkeypatch, unit_ops_access, path) -> None:
    """Strix vuln-0001: an anonymous caller never reaches the paid search provider."""
    called = []
    monkeypatch.setattr("nabla.api.tavily_route.web_search", lambda *a, **k: called.append(a) or {})
    # Client nu : la fixture partagée test_app envoie la clé par défaut.
    anonymous = TestClient(app)
    for headers in ({}, {"X-Diagnostics-Key": "wrong"}):
        response = anonymous.post(path, json={"query": "hello"}, headers=headers)
        assert response.status_code == 401, response.text
    assert called == []


def test_searxng_search_returns_503_without_url(test_app, monkeypatch, unit_ops_access) -> None:
    """SearXNG route returns 503 when SEARXNG_URL is missing (FastAPI Cloud)."""
    monkeypatch.delenv("SEARXNG_URL", raising=False)
    response = test_app.post("/v1/searxng/search", json={"query": "hello"}, headers=unit_ops_access)
    assert response.status_code == 503


def test_searxng_search_keeps_title_url_and_snippet(test_app, monkeypatch, unit_ops_access) -> None:
    """SearXNG route trims the raw JSON to the first results' title, URL and snippet."""
    seen: dict = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        rows = [{"title": f"t{i}", "url": f"https://e/{i}", "content": "c", "engine": "bing", "score": 1} for i in range(9)]
        return httpx.Response(200, json={"results": rows, "unresponsive_engines": [["google", "timeout"]]})

    real_client = httpx.Client
    monkeypatch.setenv("SEARXNG_URL", "http://searxng.test:8080/")
    monkeypatch.setattr("nabla.integrations.searxng_search.httpx.Client", lambda **kw: real_client(transport=httpx.MockTransport(_handler), **kw))
    response = test_app.post("/v1/searxng/search", json={"query": "hello", "max_results": 2}, headers=unit_ops_access)

    assert response.status_code == 200
    assert seen["url"] == "http://searxng.test:8080/search?q=hello&format=json"
    body = response.json()
    assert body["results"] == [{"title": "t0", "url": "https://e/0", "content": "c", "engine": "bing"}, {"title": "t1", "url": "https://e/1", "content": "c", "engine": "bing"}]
    assert body["unresponsive_engines"] == [["google", "timeout"]]


def test_search_providers_share_openapi_tag(test_app) -> None:
    """Tavily and SearXNG appear in one Swagger search group."""
    response = test_app.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    for path in (
        "/v1/tavily/search",
        "/v1/searxng/search",
    ):
        assert paths[path]["post"]["tags"] == ["search"]


def test_appwrite_health_returns_503_without_config(test_app, monkeypatch) -> None:
    """Appwrite route returns 503 when endpoint/project/key are not configured."""
    monkeypatch.setenv("APPWRITE_ENDPOINT", "")
    monkeypatch.setenv("APPWRITE_PROJECT_ID", "")
    monkeypatch.setenv("APPWRITE_API_KEY", "")
    response = test_app.get("/v1/appwrite/health")
    assert response.status_code == 503


def test_appwrite_health_ok_when_mocked(test_app, monkeypatch) -> None:
    """Appwrite route returns integration payload when helper succeeds."""

    def _fake() -> dict:
        return {"status": "pass"}

    monkeypatch.setattr("nabla.api.appwrite_route.appwrite_health", _fake)
    response = test_app.get("/v1/appwrite/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "pass"


@pytest.mark.skip(reason="Skipping this test for now")
def test_chain(test_app) -> None:
    """It runs and chain io_task and cpu_task."""

    expected_status: int = 200

    # when
    response = test_app.get("/chain")

    # then
    assert response.status_code == expected_status
    assert response.json() == {"path": "/chain"}
