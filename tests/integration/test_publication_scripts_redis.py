"""Real Redis execution of the Lua scripts behind the RSS feed and the status relay.

Unit tests replace ``eval`` with a Python fake: only this module proves the scripts.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import json
import os
import time

import pytest
from redis.asyncio import Redis

from nabla.api import public_status_relay as relay
from nabla.api import rss_publication as rss

_REDIS_URL = os.getenv("REDIS_INTEGRATION_URL", "").strip()
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not _REDIS_URL,
        reason="REDIS_INTEGRATION_URL is required for real Redis integration tests",
    ),
]

REVISION = "sha256:" + "a" * 64


@asynccontextmanager
async def _redis_client() -> AsyncIterator[Redis]:
    client = Redis.from_url(_REDIS_URL, decode_responses=True)
    await client.ping()
    await client.flushdb()
    try:
        yield client
    finally:
        await client.flushdb()
        await client.aclose()


def _article(number: int) -> str:
    return f"{number:064x}"


async def _publish(client: Redis, numbers: list[int], *, at: int, revision: str = REVISION, prompt: int = 1, tag: str = "traefik") -> int:
    rows = [{"article_id": _article(number), "matched": [tag], "catalogRevision": revision, "prompt_version": prompt} for number in numbers]
    batch = rss.build_batch(rows, now=at)
    return int(await client.eval(rss._CAS, 1, rss._CACHE_KEY, json.dumps(batch), at))


async def _stored(client: Redis) -> dict[str, dict]:
    return {item["article_id"]: item for item in json.loads(await client.get(rss._CACHE_KEY))["items"]}


@pytest.mark.asyncio
async def test_two_producers_merge_without_duplicates_and_replays_change_nothing() -> None:
    now = int(time.time())
    async with _redis_client() as client:
        assert await _publish(client, [1, 2], at=now - 10) == 1
        assert await _publish(client, [2, 3], at=now, tag="redis") == 1
        merged = await _stored(client)
        assert set(merged) == {_article(1), _article(2), _article(3)}
        assert merged[_article(2)] == {"article_id": _article(2), "matched": ["redis"], "seen_at": now}
        assert merged[_article(1)]["seen_at"] == now - 10  # an old article is not made younger

        before = await client.get(rss._CACHE_KEY)
        assert await _publish(client, [4], at=now) == 0  # same second: concurrent cron or replay
        assert await _publish(client, [4], at=now - 5) == 0  # out of order
        assert await client.get(rss._CACHE_KEY) == before


@pytest.mark.asyncio
async def test_articles_and_the_whole_feed_expire_after_a_day() -> None:
    now = int(time.time())
    async with _redis_client() as client:
        await _publish(client, [1], at=now - rss.MAX_ITEM_AGE_SECONDS)
        await _publish(client, [2], at=now)
        assert set(await _stored(client)) == {_article(2)}
        # Without a new publication the key disappears: the public GET then answers 503.
        assert 0 < await client.ttl(rss._CACHE_KEY) <= rss.MAX_ITEM_AGE_SECONDS


@pytest.mark.asyncio
@pytest.mark.parametrize("change", [{"revision": "sha256:" + "b" * 64}, {"prompt": 2}])
async def test_a_new_catalog_or_prompt_drops_earlier_decisions(change) -> None:
    now = int(time.time())
    async with _redis_client() as client:
        await _publish(client, [1], at=now - 10)
        await _publish(client, [2], at=now, **change)
        assert set(await _stored(client)) == {_article(2)}


@pytest.mark.asyncio
async def test_the_feed_is_bounded_and_keeps_the_newest_articles_readable() -> None:
    now = int(time.time())
    waves = rss.MAX_PUBLISHED // rss.MAX_BATCH + 2
    async with _redis_client() as client:
        for wave in range(waves):
            first = wave * rss.MAX_BATCH
            assert await _publish(client, list(range(first, first + rss.MAX_BATCH)), at=now - waves + wave) == 1
        stored = await _stored(client)
        assert len(stored) == rss.MAX_PUBLISHED
        assert _article(0) not in stored
        assert _article(waves * rss.MAX_BATCH - 1) in stored
        # What Lua wrote is what the public projection accepts, without internal fields.
        public = rss._safe_record(json.loads(await client.get(rss._CACHE_KEY)), now=now)
        assert public is not None
        assert len(public["items"]) == rss.MAX_PUBLISHED
        assert all(set(item) == {"article_id", "matched"} for item in public["items"])


@pytest.mark.asyncio
async def test_relay_keeps_only_the_latest_batch_and_expires_it() -> None:
    async def save(observed_at: str, marker: str) -> int:
        return int(await client.eval(relay._CAS, 1, relay._REDIS_KEY, observed_at, json.dumps({"observed_at": observed_at, "marker": marker}), relay.TTL))

    async with _redis_client() as client:
        assert await save("2026-12-24T03:00:00Z", "first") == 1
        assert await save("2026-12-24T03:00:00Z", "replay") == 0
        assert await save("2026-12-24T02:00:00Z", "older") == 0
        assert json.loads(await client.get(relay._REDIS_KEY))["marker"] == "first"
        assert await save("2026-12-24T04:00:00Z", "newer") == 1
        assert json.loads(await client.get(relay._REDIS_KEY))["marker"] == "newer"
        assert 0 < await client.ttl(relay._REDIS_KEY) <= relay.TTL
