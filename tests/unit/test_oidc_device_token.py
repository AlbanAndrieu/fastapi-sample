"""Device-flow token script: URL guards and polling contract (no network)."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/auth/oidc_device_token.py"
SPEC = importlib.util.spec_from_file_location("oidc_device_token", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

DEVICE = {"device_code": "dc", "interval": 1, "expires_in": 60}


@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1:8080/realms/r", "http://localhost:8000/x", "https://kc.example.test/realms/r"],
)
def test_accepted_urls(url: str) -> None:
    assert MODULE.check_url(url) == url


def test_plain_http_outside_loopback_is_refused() -> None:
    with pytest.raises(ValueError, match="insecure"):
        MODULE.check_url("http://kc.example.test/realms/r")


def test_token_is_only_sent_to_loopback() -> None:
    with pytest.raises(ValueError, match="non-loopback"):
        MODULE.check_url("https://fastapi-sample.example.test/keycloak/protected", loopback_only=True)
    # Lookalike host must not pass as loopback.
    with pytest.raises(ValueError, match="non-loopback"):
        MODULE.check_url("http://127.0.0.1.evil.test/", loopback_only=True)


def test_discovery_cannot_move_endpoints_to_another_origin() -> None:
    issuer = "https://login.example.test/tenant/v2.0"
    assert MODULE.same_origin("https://login.example.test/tenant/oauth2/v2.0/token", issuer)
    with pytest.raises(ValueError, match="issuer origin"):
        MODULE.same_origin("https://evil.test/token", issuer)


def test_poll_waits_through_pending_and_slow_down() -> None:
    replies = iter([(400, {"error": "authorization_pending"}), (400, {"error": "slow_down"}), (200, {"access_token": "t"})])
    sleeps: list[int] = []
    body = MODULE.poll("https://x.test/token", "cli", DEVICE, post=lambda *_: next(replies), sleep=sleeps.append)
    assert body["access_token"] == "t"  # noqa: S105 - fake token
    assert sleeps == [1, 1, 6]


def test_poll_stops_on_denial() -> None:
    with pytest.raises(RuntimeError, match="access_denied"):
        MODULE.poll("https://x.test/token", "cli", DEVICE, post=lambda *_: (400, {"error": "access_denied"}), sleep=lambda _: None)


def test_opener_does_not_send_default_python_user_agent():
    # Cloudflare refuse « Python-urllib/x.y » (403) devant Keycloak.
    agents = [value for name, value in MODULE.OPENER.addheaders if name.lower() == "user-agent"]
    assert agents == ["fastapi-sample-oidc-device/1"]
