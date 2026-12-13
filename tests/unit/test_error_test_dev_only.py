"""La route de démo /error_test n'existe qu'en ENV=dev."""

import pytest


def test_error_test_is_hidden_outside_dev(test_app, monkeypatch) -> None:
    monkeypatch.setenv("ENV", "prod")

    response = test_app.get("/error_test")

    assert response.status_code == 404
    assert "Internal server error" not in response.text


def test_error_test_still_fails_in_dev(test_app, monkeypatch) -> None:
    monkeypatch.setenv("ENV", "dev")

    # TestClient relance l'exception volontaire au lieu de renvoyer le 500.
    with pytest.raises(ValueError, match="value error"):
        test_app.get("/error_test")


def test_profile_me_is_hidden_outside_dev(test_app, monkeypatch) -> None:
    # En production, son auto-appel HTTP expirait en 500 « Internal server error » (ZAP 10023).
    monkeypatch.setenv("ENV", "prod")

    response = test_app.get("/profile-me")

    assert response.status_code == 404
    assert "Internal server error" not in response.text
