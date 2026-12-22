"""Langfuse prompt client contract (SDK v3+): prompt fetch only, never tracing."""

from __future__ import annotations

import pytest

from nabla.integrations import langfuse_prompts


@pytest.fixture(autouse=True)
def _fresh_client():
    langfuse_prompts.clear_langfuse_client_cache()
    yield
    langfuse_prompts.clear_langfuse_client_cache()


def test_client_disables_tracing_and_uses_base_url(monkeypatch):
    captured: dict[str, object] = {}
    monkeypatch.setattr(langfuse_prompts, "Langfuse", lambda **kwargs: captured.update(kwargs) or object())
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", " pk-fixture ")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-fixture")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://langfuse.example.test/")

    langfuse_prompts._langfuse_client()

    assert captured == {
        "public_key": "pk-fixture",
        "secret_key": "sk-fixture",
        "base_url": "https://langfuse.example.test",
        "tracing_enabled": False,
    }


def test_missing_credentials_return_fallback_without_client(monkeypatch):
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    monkeypatch.setattr(langfuse_prompts, "Langfuse", lambda **_: pytest.fail("client must not be built"))

    assert langfuse_prompts.resolve_langfuse_text_prompt("p", fallback="local") == "local"
