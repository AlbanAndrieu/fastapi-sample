from functools import lru_cache
from typing import Annotated, Any

import anyio
import pybreaker
import sentry_sdk
from dotenv import load_dotenv
from fastapi import APIRouter
from pydantic import BaseModel, Field, field_validator
from tenacity import retry, stop_after_attempt, wait_exponential

from deepagents import create_deep_agent
from deepagents.backends.utils import create_file_data

from nabla.deepagents.llm_factory import build_chat_llm
from nabla.deepagents.skill_files import SKILLS_DIR as _SKILLS_DIR
from nabla.api.users import bababou
from nabla.api.users import me as alban_me
from nabla.integrations.openrag_mcp_tools import build_openrag_mcp_tools
from nabla.utils.logger import logger

router = APIRouter()

# Made base from https://pub.towardsai.net/building-ai-workflows-with-fastapi-and-langgraph-step-by-step-guide-599937ab84f3

load_dotenv()


_WORKFLOW_TOOLS = (
    alban_me.fetch_my_profile,
    bababou.fetch_bababou_public_page,
)

_TOOLS_WITH_USER_QUESTION_FALLBACK = frozenset(
    {
        alban_me.fetch_my_profile.name,
        bababou.fetch_bababou_public_page.name,
    },
)


# Reviewed skills shipped with the app. A request names them; it never sends skill text.
_SKILLS_SOURCE = "/skills/"
SkillName = Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=64)]


def available_skills() -> frozenset[str]:
    return frozenset(path.parent.name for path in _SKILLS_DIR.glob("*/SKILL.md"))


def _skill_files(names: tuple[str, ...]) -> dict[str, Any]:
    """Per-invocation state files: Deep Agents lists them in the system prompt."""
    return {f"{_SKILLS_SOURCE}{name}/SKILL.md": create_file_data((_SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")) for name in names}


def _mcp_clients_signature() -> tuple[tuple[str, str | None, tuple[str, ...], bool], ...]:
    """Stable signature so the deep agent is rebuilt when MCP client definitions change."""
    from nabla.config_settings import get_settings  # noqa: PLC0415

    return tuple((c.name, c.command, tuple(c.args), c.enabled) for c in get_settings().mcp_clients)


# Configure separate circuit breakers for the two external services:
# Both fail after 2 consecutive errors and open the circuit for 10 seconds.
circuit_breaker_llm = pybreaker.CircuitBreaker(fail_max=2, reset_timeout=10)


# LiteLLM group per skill (owner decision 05/12, docs/model-evaluation-results.md): gpt-4.1-mini
# for RSS triage and profile questions; `legal` (gpt-4.1, fallback qwen3.5:4b) for the lawyer
# skill. Other requests keep DEFAULT_CHAT_MODEL. Never an uncensored model: /run is public.
SKILL_MODELS = {"rss-triage": "gpt-4.1-mini", "profile-research": "gpt-4.1-mini", "bababou-lawyer": "legal"}
# Pentest skills run only on the owner route, on the LiteLLM `uncensored` group (owner decision 05/12).
OWNER_ONLY_SKILLS = frozenset({"model-security-eval"})


def skill_model(skills: tuple[str, ...]) -> str | None:
    """LiteLLM group of these skills; None (default model) without LiteLLM or when they disagree."""
    from nabla.config_settings import get_settings  # noqa: PLC0415

    if not (get_settings().litellm_url or "").strip():
        return None  # Azure/OpenAI fallbacks only know their own deployment names
    models = {SKILL_MODELS[name] for name in skills if name in SKILL_MODELS}
    return models.pop() if len(models) == 1 else None


@lru_cache(maxsize=4)
def _get_workflow_llm(model: str | None = None):
    return build_chat_llm(model_name=model)


@lru_cache(maxsize=16)
def _build_workflow_agent(_sig: tuple[tuple[str, str, tuple[str, ...], bool], ...], model: str | None = None) -> Any:
    """Compiled Deep Agents harness (LangGraph under the hood)."""
    return create_agent_for(_get_workflow_llm(model))


def create_agent_for(llm: Any) -> Any:
    """The /run harness (tools, skills, prompt) on a given chat model; also used by owner routes."""
    tools = list(_WORKFLOW_TOOLS) + build_openrag_mcp_tools()
    return create_deep_agent(
        model=llm,
        tools=tools,
        system_prompt=alban_me.get_agent_system_prompt(),
        skills=[_SKILLS_SOURCE],
        debug=False,
        name="nabla-deep-agent",
    )


def _get_workflow_agent(model: str | None = None) -> Any:
    return _build_workflow_agent(_mcp_clients_signature(), model)


def _invoke_agent(message: str, skills: tuple[str, ...] = ()) -> str:
    return invoke_agent(_get_workflow_agent(skill_model(skills)), message, skills)


def invoke_agent(agent: Any, message: str, skills: tuple[str, ...] = ()) -> str:
    state: dict[str, Any] = {"messages": [{"role": "user", "content": message}]}
    if skills:
        state["files"] = _skill_files(skills)
    result = agent.invoke(state)
    messages = result.get("messages") or []
    if not messages:
        return ""
    last = messages[-1]
    return getattr(last, "content", "") or ""


@retry(wait=wait_exponential(multiplier=1, min=2, max=10), stop=stop_after_attempt(3))
def safe_invoke_llm(message: str, skills: tuple[str, ...] = ()):
    return _invoke_agent(message, skills)


def answer_question(state: dict) -> dict:
    logger.info(f"Received input: {state['user_input']}")
    try:
        response = safe_invoke_llm(state["user_input"], tuple(state.get("skills", ())))
        logger.info("LLM response generated")
        return {"answer": response}
    except Exception as e:
        return {"answer": f"Error: {e!s}"}


class RequestData(BaseModel):
    user_input: str = Field(min_length=1, max_length=500)
    skills: list[SkillName] = Field(default_factory=list, max_length=3)

    @field_validator("skills")
    @classmethod
    def _reviewed_skills_only(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - available_skills())
        if unknown:
            raise ValueError(f"unknown skills {unknown}; available: {sorted(available_skills())}")
        if owner_only := sorted(set(value) & OWNER_ONLY_SKILLS):
            raise ValueError(f"owner-only skills {owner_only}: use POST /private/ops/ai/pentest")
        return list(dict.fromkeys(value))


@router.post("/run")
# TODO @circuit_breaker_llm
async def run_workflow(data: RequestData):
    # Groups LangGraph + LangChain LLM spans under one trace root (Sentry AI monitoring).
    with sentry_sdk.start_transaction(name="nabla-ai-workflow", op="ai.langgraph"):
        result = await anyio.to_thread.run_sync(
            lambda: answer_question({"user_input": data.user_input, "skills": data.skills}),
        )
    return {"result": result["answer"]}
