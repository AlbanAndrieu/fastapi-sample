"""/test/login, /test/users/register and /test/users/{id} run on the synchronous get_session.

Regression: the handlers awaited a sync Session.execute(), so every call
returned 500 whatever the input, which ZAP reported as SQL injection (40018).
"""

import pytest
from fastapi.testclient import TestClient

from nabla.api.db.database import get_session
from nabla.api.users.users import validate_is_authenticated
from server_app import app


@pytest.fixture(autouse=True)
def _dev_env(monkeypatch):
    # Les routes /test sont réservées à ENV=dev (nabla/api/dev_only.py).
    monkeypatch.setenv("ENV", "dev")


class _Result:
    def __init__(self, row):
        self._row = row

    def scalar(self):
        return self._row


class _SyncSession:
    """Mirrors SessionLocal: plain (non-awaitable) execute/commit."""

    def __init__(self):
        self.added = []

    def execute(self, *_args, **_kwargs):
        return _Result(None)

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        pass

    def get(self, _model, _ident):
        return None


@pytest.fixture
def client(unit_ops_access):
    session = _SyncSession()

    async def _override():
        yield session

    app.dependency_overrides[get_session] = _override
    try:
        yield TestClient(app, raise_server_exceptions=False, headers=unit_ops_access), session
    finally:
        app.dependency_overrides.pop(get_session, None)


BODY = {"user_id": "zap", "name": "zap", "email": "zap@example.com", "password": "x"}


@pytest.mark.parametrize("field,value", [(None, None), ("name", "ZAP'"), ("password", ";"), ("email", "'")])
def test_login_unknown_user_is_401_not_500(client, field, value):
    http, _ = client
    body = dict(BODY)
    if field:
        body[field] = value
    response = http.post("/test/login", json=body)
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials"}


def test_register_uses_the_sync_session(client):
    http, session = client
    response = http.post("/test/users/register", json=BODY)
    assert response.status_code == 201
    assert len(session.added) == 1
    assert "password" not in response.json()


def test_get_user_queries_the_sync_session(client):
    # Was always 500: get_db() was called without its engine argument.
    http, _ = client
    app.dependency_overrides[validate_is_authenticated] = lambda: None
    try:
        response = http.get("/test/users/7")
    finally:
        app.dependency_overrides.pop(validate_is_authenticated, None)
    assert response.status_code == 404
    assert response.json() == {"detail": "User not found"}
