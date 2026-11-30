"""Offline-testable FreshRSS relevance pipeline; no external fallback or writeback."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections.abc import Awaitable, Callable, Sequence

PROMPT_NAME = "nabla-homelab-rss-relevance"
PROMPT_LABEL = "production"


def _checked_verdict(raw: str, technologies: Sequence[str]) -> tuple[bool, list[str], str] | None:
    """Return (relevant, matched, reason) for an on-contract model answer, else None."""
    if not isinstance(raw, str) or len(raw) > 4096:
        raise ValueError("invalid classification")  # adapter fault, not a model answer
    try:
        verdict = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(verdict, dict) or set(verdict) != {"relevant", "matched", "reason"}:
        return None
    relevant, matches, reason = verdict["relevant"], verdict["matched"], verdict["reason"]
    if (
        type(relevant) is not bool
        or not isinstance(matches, list)
        or not all(isinstance(x, str) and x in technologies for x in matches)
        or not isinstance(reason, str)
        or (relevant and not matches)
    ):
        return None
    # The model overshoots the 300-character hint; the reason is display text, so bound it.
    return relevant, matches, reason[:300]


async def filter_articles(
    *,
    catalog_revision: str,
    technologies: Sequence[str],
    fetch_articles: Callable[[], Awaitable[list[dict]]],
    load_prompt: Callable[[str, str], Awaitable[tuple[str, int]]],
    classify_litellm: Callable[[str, str], Awaitable[str]],
) -> list[dict]:
    """Only allowlisted, bounded metadata goes to the dedicated LiteLLM adapter.

    The adapter must enforce homelab-only URL/model and no fallback; this
    orchestration contract is deliberately not wired to production until then.
    """
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", catalog_revision):
        raise ValueError("invalid catalog revision")
    if not 1 <= len(technologies) <= 250 or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._+/#-]{0,79}", x) for x in technologies):
        raise ValueError("invalid technology projection")
    async with asyncio.timeout(30):
        prompt, version = await load_prompt(PROMPT_NAME, PROMPT_LABEL)
        if not prompt or len(prompt) > 8000 or type(version) is not int or version <= 0:
            raise ValueError("unverified managed prompt")
        articles = await fetch_articles()
        result = []
        classified = rejected = 0
        seen: set[str] = set()
        for article in articles[:20]:
            identity = article.get("id")
            title = article.get("title")
            summary = article.get("summary", "")
            if not isinstance(identity, str) or not 1 <= len(identity) <= 250 or identity in seen:
                continue
            if not isinstance(title, str) or not isinstance(summary, str):
                continue
            seen.add(identity)
            content = json.dumps(
                {
                    "technologies": sorted(set(technologies)),
                    "article": {"title": title[:300], "summary": summary[:2000]},
                },
                ensure_ascii=False,
            )
            classified += 1
            verdict = _checked_verdict(await classify_litellm(prompt, content), technologies)
            if verdict is None:
                # One malformed answer drops only its article, which is never published.
                rejected += 1
                continue
            relevant, matches, reason = verdict
            if not relevant:
                continue
            row = {
                "article_id": identity,
                "title": title[:300],
                "matched": sorted(set(matches)),
                "reason": reason,
                "catalogRevision": catalog_revision,
                "prompt_version": version,
                "content_sha256": hashlib.sha256(content.encode()).hexdigest(),
            }
            result.append(row)
        if classified and rejected == classified:
            # Every answer off-contract is a model/prompt fault, not "nothing relevant".
            raise ValueError("invalid classification values")
        return result
