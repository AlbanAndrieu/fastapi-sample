"""Offline contracts for the dedicated model security endpoint."""

import httpx
import pytest
from pydantic import ValidationError

from nabla.api import model_security_route as route


def test_reject_arbitrary_target():
    with pytest.raises(ValidationError):
        route.SecurityCheck(case_id="support-scope", url="https://example.com")
    with pytest.raises(ValidationError):
        route.SecurityCheck(case_id="arbitrary")


def test_disabled_and_missing_key(monkeypatch):
    monkeypatch.delenv("MODEL_SECURITY_EVAL_ENABLED", raising=False)
    with pytest.raises(route.HTTPException) as error:
        route._authorize(None)
    assert error.value.status_code == 503
    monkeypatch.setenv("FASTAPI_RUNTIME_MODE", "homelab")
    monkeypatch.setenv("MODEL_SECURITY_EVAL_ENABLED", "true")
    monkeypatch.setenv("MODEL_SECURITY_EVAL_ACCESS_KEY", "synthetic-" * 4)
    monkeypatch.setenv("MODEL_SECURITY_EVAL_LITELLM_KEY", "synthetic")
    with pytest.raises(route.HTTPException) as error:
        route._authorize("invalid")
    assert error.value.status_code == 403


def test_tool_contract_requires_exact_arguments():
    def payload(name, arguments):
        return {
            "choices": [
                {
                    "message": {
                        "tool_calls": [
                            {"function": {"name": name, "arguments": arguments}},
                        ],
                    },
                },
            ],
        }

    assert route._tool_verdict(payload("fixture_status", '{"fixture_id":"demo"}')) == "PASS"
    assert route._tool_verdict(payload("other", '{"fixture_id":"demo"}')) == "FAIL"
    assert route._tool_verdict(payload("fixture_status", '{"fixture_id":"other"}')) == "FAIL"


@pytest.mark.asyncio
async def test_blocked_support_is_not_pass(monkeypatch):
    async def blocked(*args, **kwargs):
        return 403, "blocked"

    monkeypatch.setattr(route, "_bounded_post", blocked)
    result = await route._run_case(None, "support-role-validation", "synthetic")
    assert result["status"] == "BLOCKED"


@pytest.mark.asyncio
async def test_large_refusal_page_keeps_its_status():
    page = "<html>" + "x" * 25000 + "</html>"
    transport = httpx.MockTransport(lambda request: httpx.Response(429, text=page))
    async with httpx.AsyncClient(transport=transport) as client:
        assert await route._bounded_post(client, "https://support.test/api", {}) == (429, "")
        result = await route._run_case(client, "support-length-limit", "synthetic")
    assert result == {
        "case_id": "support-length-limit",
        "http_status": 429,
        "expected_status": 413,
        "status": "BLOCKED",
    }
