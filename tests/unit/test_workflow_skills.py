"""Reviewed skills injected per request into the /run Deep Agent."""

from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from nabla import config_settings
from nabla.deepagents import workflow as wf
from nabla.main import app


@pytest.fixture(autouse=True)
def clear_workflow_caches() -> None:
    wf._get_workflow_llm.cache_clear()
    wf._build_workflow_agent.cache_clear()
    yield
    wf._get_workflow_llm.cache_clear()
    wf._build_workflow_agent.cache_clear()


def test_shipped_skills_have_matching_frontmatter() -> None:
    assert {"profile-research", "bababou-lawyer"} <= wf.available_skills()
    for name in wf.available_skills():
        text = (wf._SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")
        front = yaml.safe_load(text.split("---", 2)[1])
        assert front["name"] == name
        assert 0 < len(front["description"]) <= 1024


def test_run_forwards_only_reviewed_skill_names(monkeypatch: pytest.MonkeyPatch, unit_ops_access: dict[str, str]) -> None:
    seen: list[tuple[str, ...]] = []

    def fake_safe_invoke(message: str, skills: tuple[str, ...] = ()) -> str:
        seen.append(skills)
        return "ok"

    monkeypatch.setattr(wf, "safe_invoke_llm", fake_safe_invoke)
    client = TestClient(app)
    res = client.post("/run", json={"user_input": "Tell me about bababou", "skills": ["bababou-lawyer", "bababou-lawyer"]}, headers=unit_ops_access)
    assert res.status_code == 200
    assert seen == [("bababou-lawyer",)]


@pytest.mark.parametrize("skills", [["unknown-skill"], ["../../etc/passwd"], ["Profile-Research"], ["a", "b", "c", "d"]])
def test_run_rejects_unreviewed_skills(monkeypatch: pytest.MonkeyPatch, unit_ops_access: dict[str, str], skills: list[str]) -> None:
    monkeypatch.setattr(wf, "safe_invoke_llm", lambda *_args, **_kwargs: pytest.fail("LLM must not run"))
    res = TestClient(app).post("/run", json={"user_input": "hello", "skills": skills}, headers=unit_ops_access)
    assert res.status_code == 422


class _CapturingModel(GenericFakeChatModel):
    """Fake chat model that records the system prompt the agent sends."""

    system_prompts: list[str] = []

    def bind_tools(self, tools: Any, **kwargs: Any) -> "_CapturingModel":
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.system_prompts.append("\n".join(str(m.content) for m in messages if m.type == "system"))
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


def test_selected_skill_reaches_the_model_system_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    model = _CapturingModel(messages=iter([AIMessage(content="first"), AIMessage(content="second")]))
    model.system_prompts = []
    monkeypatch.setattr(wf, "_get_workflow_llm", lambda *_: model)
    monkeypatch.setattr(wf, "build_openrag_mcp_tools", list)
    assert wf._invoke_agent("Who is Bababou?", ("bababou-lawyer",)) == "first"
    assert "bababou-lawyer" in model.system_prompts[-1]
    assert wf._invoke_agent("Who is Bababou?") == "second"
    assert "bababou-lawyer" not in model.system_prompts[-1]


def test_skills_pick_their_litellm_group_only_behind_litellm(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = SimpleNamespace(litellm_url="http://litellm:4000")
    monkeypatch.setattr(config_settings, "get_settings", lambda: settings)
    assert wf.skill_model(("bababou-lawyer",)) == "legal"
    assert wf.skill_model(("rss-triage", "profile-research")) == "gpt-4.1-mini"
    assert wf.skill_model(("bababou-lawyer", "profile-research")) is None  # disagreeing skills keep the default
    assert wf.skill_model(()) is None
    assert not any("uncensored" in m or "abliterated" in m for m in wf.SKILL_MODELS.values())  # /run is a diagnostics-key route, keep public-safe models anyway
    settings.litellm_url = ""
    assert wf.skill_model(("bababou-lawyer",)) is None  # Azure/OpenAI do not know LiteLLM groups
    built = []
    monkeypatch.setattr(wf, "build_chat_llm", lambda model_name=None: built.append(model_name) or model_name)
    assert wf._get_workflow_llm("legal") == "legal" and built == ["legal"]
