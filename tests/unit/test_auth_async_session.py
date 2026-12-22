"""/auth/register et /auth/request-verify-token passent par la session asynchrone.

Régression : fastapi-users fait ``await session.execute`` ; avec la Session sync,
chaque appel renvoyait 500 « Internal server error », signalé par ZAP 10023.
"""

import secrets
import uuid

import pytest
from fastapi.testclient import TestClient

from nabla.api.db.database import get_async_session
from server_app import app


class _Result:
    def unique(self):
        return self

    def scalar_one_or_none(self):
        return None


class _AsyncSession:
    """Imite AsyncSession : execute/commit/refresh sont awaitables."""

    def __init__(self):
        self.added = []

    async def execute(self, *_args, **_kwargs):
        return _Result()

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        pass

    async def refresh(self, obj):
        # Valeurs par défaut que PostgreSQL remplit à l'insertion.
        obj.id = obj.id or uuid.uuid4()
        for flag in ("is_active", "is_superuser", "is_verified"):
            if getattr(obj, flag) is None:
                setattr(obj, flag, flag == "is_active")


@pytest.fixture
def client(unit_ops_access):
    # /auth est une route INTERNAL (clé diagnostics) depuis la classification Strix.
    session = _AsyncSession()

    async def _override():
        yield session

    app.dependency_overrides[get_async_session] = _override
    try:
        yield TestClient(app, raise_server_exceptions=False, headers=unit_ops_access), session
    finally:
        app.dependency_overrides.pop(get_async_session, None)


def test_request_verify_token_unknown_email_is_202_not_500(client):
    test_client, _ = client

    response = test_client.post("/auth/request-verify-token", json={"email": "zap@example.com"})

    assert response.status_code == 202
    assert "Internal server error" not in response.text


def test_register_uses_async_session(client):
    test_client, session = client

    response = test_client.post(
        "/auth/register",
        json={"email": "zap@example.com", "password": secrets.token_urlsafe(16), "name": "zap"},
    )

    assert response.status_code != 500, response.text
    assert session.added, "l'utilisateur doit être ajouté via la session asynchrone"


def test_register_persists_the_required_name(client):
    test_client, session = client

    response = test_client.post(
        "/auth/register",
        json={"email": "named@example.com", "password": secrets.token_urlsafe(16), "name": "zap"},
    )

    assert response.status_code == 201, response.text
    # La colonne user.name est NOT NULL : un nom perdu donnait un 500 en production.
    assert session.added[0].name == "zap"


@pytest.mark.parametrize("payload", [{}, {"name": ""}, {"name": "a\x00b"}])
def test_register_rejects_missing_or_invalid_name_with_422(client, payload):
    test_client, session = client

    response = test_client.post(
        "/auth/register",
        json={"email": "zap@example.com", "password": secrets.token_urlsafe(16), **payload},
    )

    assert response.status_code == 422, response.text
    assert not session.added
