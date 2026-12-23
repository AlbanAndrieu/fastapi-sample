"""/test/users/{id} only ever returns the caller's own account.

The JWT is issued and verified by the real fastapi-users strategy; only the
user table is replaced.
"""

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient

from nabla.api.users.models import User, get_user_db
from nabla.api.users.users import get_jwt_strategy
from server_app import app


def _user(name: str, *, active: bool = True) -> User:
    return User(
        id=uuid.uuid4(),
        name=name,
        email=f"{name}@example.com",
        hashed_password="unused-hash",  # noqa: S106  # nosec B106
        is_active=active,
        is_superuser=False,
        is_verified=True,
    )


ALICE = _user("alice")
BOB = _user("bob")
DISABLED = _user("disabled", active=False)


class _UserDb:
    async def get(self, user_id: uuid.UUID) -> User | None:
        return {user.id: user for user in (ALICE, BOB, DISABLED)}.get(user_id)


@pytest.fixture
def get_as(monkeypatch, unit_ops_access):
    monkeypatch.setenv("ENV", "dev")
    app.dependency_overrides[get_user_db] = _UserDb
    client = TestClient(app, raise_server_exceptions=False, headers=unit_ops_access)

    def _get(user_id: object, caller: User | None):
        headers = {}
        if caller is not None:
            token = asyncio.run(get_jwt_strategy().write_token(caller))
            headers["Authorization"] = f"Bearer {token}"
        return client.get(f"/test/users/{user_id}", headers=headers)

    try:
        yield _get
    finally:
        app.dependency_overrides.pop(get_user_db, None)


def test_caller_reads_their_own_account_without_the_password_hash(get_as):
    response = get_as(ALICE.id, ALICE)
    assert response.status_code == 200
    assert response.json() == {
        "id": str(ALICE.id),
        "email": "alice@example.com",
        "is_active": True,
        "is_superuser": False,
        "is_verified": True,
    }


def test_another_account_is_indistinguishable_from_an_unknown_id(get_as):
    other = get_as(BOB.id, ALICE)
    unknown = get_as(uuid.uuid4(), ALICE)
    assert other.status_code == unknown.status_code == 404
    assert other.json() == unknown.json() == {"detail": "User not found"}


@pytest.mark.parametrize("caller", [None, DISABLED], ids=["anonymous", "inactive"])
def test_callers_without_an_active_account_are_refused(get_as, caller):
    assert get_as(DISABLED.id, caller).status_code == 401


def test_non_uuid_id_is_rejected(get_as):
    assert get_as(7, ALICE).status_code == 422
