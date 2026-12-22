"""Les routes de démo /test sont réservées à ENV=dev (surface ZAP réduite)."""

import secrets

import bcrypt
import pytest
from fastapi.testclient import TestClient

from nabla.api.auth.jwt_tokens import get_password_hash, verify_password
from server_app import app

client = TestClient(app)


@pytest.mark.parametrize("path", ["/test/invalid", "/test/env", "/test/users/current"])
def test_test_routes_are_404_outside_dev(monkeypatch, unit_ops_access, path):
    # Même avec la clé diagnostics (route INTERNAL), /test reste fermé hors ENV=dev.
    monkeypatch.setenv("ENV", "prod")
    assert client.get(path, headers=unit_ops_access).status_code == 404


def test_test_routes_refuse_anonymous_callers(monkeypatch, unit_ops_access):
    monkeypatch.setenv("ENV", "dev")
    assert client.get("/test/invalid").status_code == 401


def test_test_routes_answer_in_dev(monkeypatch, unit_ops_access):
    monkeypatch.setenv("ENV", "dev")
    assert client.get("/test/invalid", headers=unit_ops_access).status_code == 500


def test_pwdlib_hashes_with_argon2_and_still_verifies_bcrypt():
    # Valeurs générées à l'exécution : aucun mot de passe littéral dans le dépôt.
    secret = secrets.token_urlsafe(16)
    assert get_password_hash(secret).startswith("$argon2")
    legacy = bcrypt.hashpw(secret.encode(), bcrypt.gensalt(rounds=4)).decode()
    assert verify_password(secret, legacy)
    assert not verify_password(secrets.token_urlsafe(16), legacy)
