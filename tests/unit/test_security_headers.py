"""En-têtes de sécurité sur toutes les réponses (ZAP 10020/10021/10063, H13)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from nabla.app_factory import create_app
from nabla.app_features import AppFeatures
from nabla.security_headers import DEFAULT_SECURITY_HEADERS


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app(AppFeatures.minimal()), raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/docs", 200),
        ("/openapi.json", 200),
        ("/api/topology", 200),
        ("/api/data", 200),
        ("/api/assets/api-base.css", 200),
        ("/v2/version", 200),
        ("/absent", 404),
        ("/api/items/not-a-number", 422),
        ("/favicon.ico", 307),
    ],
)
def test_every_response_carries_the_defaults(client, path, status) -> None:
    response = client.get(path, follow_redirects=False)
    assert response.status_code == status
    for name, value in DEFAULT_SECURITY_HEADERS.items():
        assert response.headers.get_list(name) == [value]


def test_a_guard_refusal_carries_the_defaults(client) -> None:
    response = client.get("/api/homelab/status")
    assert response.status_code in {401, 503}  # 503 tant qu'aucune clé n'est configurée
    assert response.headers["x-content-type-options"] == "nosniff"


def test_a_route_keeps_its_own_stricter_policy(client) -> None:
    response = client.get("/api", headers={"host": "testserver"})
    assert response.headers.get_list("referrer-policy") == ["no-referrer"]
    assert response.headers.get_list("x-frame-options") == ["DENY"]
    assert response.headers["content-security-policy"] == "frame-ancestors 'none'"
