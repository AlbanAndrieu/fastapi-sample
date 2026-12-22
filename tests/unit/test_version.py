"""Tests for version resolution and the public endpoint."""

from types import SimpleNamespace

from fastapi.testclient import TestClient
from pydantic import SecretStr

from nabla import __version__
from nabla.main import app
from nabla.version import API_VERSION, resolve_build_revision, resolve_release_version


def test_empty_baked_build_revision_falls_back_to_git_sha(monkeypatch):
    # Unstamped Docker builds bake BUILD_REVISION="" into the image environment.
    monkeypatch.setenv("BUILD_REVISION", "")
    monkeypatch.setenv("GIT_SHA", "c" * 40)

    assert resolve_build_revision() == "c" * 40

    monkeypatch.setenv("BUILD_REVISION", "b" * 40)
    assert resolve_build_revision() == "b" * 40


def test_release_version_environment_override(monkeypatch):
    monkeypatch.setenv("RELEASE_VERSION", "v2.4.6")

    assert resolve_release_version() == "2.4.6"


def test_invalid_release_version_uses_generated_fallback(monkeypatch):
    monkeypatch.setenv("RELEASE_VERSION", "unknown")

    assert resolve_release_version() == __version__


def test_version_endpoint_exposes_api_release_and_mcp_metadata(monkeypatch):
    monkeypatch.setattr("nabla.api.v2.get_settings", lambda: SimpleNamespace(mcp_ops_key=SecretStr("k")))
    response = TestClient(app).get("/v2/version")

    assert response.status_code == 200
    payload = response.json()
    assert payload["version"] == f"{API_VERSION}+{__version__}"
    assert payload["api_version"] == API_VERSION
    assert payload["release_version"] == __version__
    assert "build_revision" in payload
    assert payload["service"] == "fastapi-sample"
    assert payload["mcp"]["available"] is True
    assert payload["mcp"]["transport"] == "streamable-http"
    assert payload["mcp"]["endpoint"] == "/mcp"
    assert payload["mcp"]["openapi_endpoint"] == "/openapi.json"
    assert payload["mcp"]["api_ui"] == "/api"
    assert payload["knowledge"]["alban_profile"] == "https://www.albanandrieu.com/"


def test_version_endpoint_exposes_the_fastapi_cloud_deployment_id(monkeypatch):
    monkeypatch.delenv("FASTAPICLOUD_DEPLOYMENT_ID", raising=False)
    assert TestClient(app).get("/v2/version").json()["deployment_id"] is None
    monkeypatch.setenv("FASTAPICLOUD_DEPLOYMENT_ID", "deploy-example")
    assert TestClient(app).get("/v2/version").json()["deployment_id"] == "deploy-example"


def test_version_endpoint_does_not_advertise_mcp_without_ops_key(monkeypatch):
    monkeypatch.setattr("nabla.api.v2.get_settings", lambda: SimpleNamespace(mcp_ops_key=None))

    payload = TestClient(app).get("/v2/version").json()

    assert payload["mcp"]["available"] is False
    assert payload["mcp"]["endpoint"] is None
    assert payload["mcp"]["transport"] is None
    assert payload["mcp"]["openapi_endpoint"] == "/openapi.json"
