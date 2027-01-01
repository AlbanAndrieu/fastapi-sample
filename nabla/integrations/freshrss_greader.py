"""Read-only, bounded FreshRSS GReader fetch for a dedicated service account.

A FreshRSS GoogleLogin token can also write. Deploy the service account with
only approved public subscriptions; this client never calls write endpoints.
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx

G_READER_ROOT = "https://freshrss.albandrieu.com/api/greader.php/reader/api/0/"
# On TrueNAS the App reaches FreshRSS on the LAN, without the Cloudflare Access hop.
LAN_G_READER_ROOT = "http://172.17.0.24:30108/api/greader.php/reader/api/0/"
_ALLOWED_ROOTS = frozenset({G_READER_ROOT, LAN_G_READER_ROOT})
MAX_RESPONSE_BYTES = 1_500_000
MAX_ARTICLES = 20
MAX_RELEASE_STREAMS = 16
_RELEASE_STREAM = re.compile(r"stream/contents/feed/[0-9]{1,20}\?output=json&n=100")
_RELEASE_FEED = re.compile(r"https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9_.-]+/releases\.atom")


class FreshRSSUnavailable(RuntimeError):
    """An opaque upstream/configuration failure without sensitive content."""


def _public_https_source(value: object) -> bool:
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        url = urlsplit(value)
        host = (url.hostname or "").casefold().rstrip(".")
        if (
            url.scheme != "https"
            or not host
            or "." not in host
            or url.username
            or url.password
            or url.fragment
            or host.endswith((".local", ".lan", ".internal", ".int.albandrieu.com"))
            or url.port not in (None, 443)
        ):
            return False
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return True
    except ValueError:
        return False
    return False


class _RSSPlainText(HTMLParser):
    """Bounded HTML-to-text projection: untrusted RSS markup is never executable."""

    _IGNORED = frozenset({"script", "style", "template", "iframe", "svg"})
    _BREAKS = frozenset({"br", "p", "div", "li", "h1", "h2", "h3", "h4", "blockquote"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._IGNORED:
            self.ignored_depth += 1
        elif not self.ignored_depth and tag in self._BREAKS:
            self.parts.append(" ")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if not self.ignored_depth and tag in self._BREAKS:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._IGNORED and self.ignored_depth:
            self.ignored_depth -= 1
        elif not self.ignored_depth and tag in self._BREAKS:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.ignored_depth:
            self.parts.append(data)


_BIDI_CONTROLS = re.compile("[\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


def _plain_text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    # Bound CPU/memory before parsing, and decode escaped markup *before*
    # stripping active tags (e.g. &lt;script&gt;).
    parser = _RSSPlainText()
    parser.feed(unescape(value[: min(32768, max(4096, limit * 16))]))
    parser.close()
    cleaned = _BIDI_CONTROLS.sub("", "".join(parser.parts))
    cleaned = "".join(" " if ord(char) < 32 or ord(char) == 127 else char for char in cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()[:limit]


def greader_root() -> str:
    """FRESHRSS_GREADER_ROOT selects one of two fixed roots; anything else is refused (no SSRF)."""
    value = os.getenv("FRESHRSS_GREADER_ROOT", "").strip() or G_READER_ROOT
    if value not in _ALLOWED_ROOTS:
        raise FreshRSSUnavailable("FreshRSS GReader root not allowlisted")
    return value


async def _read_document(client: httpx.AsyncClient, path: str, headers: dict[str, str]) -> dict:
    if path not in (
        "subscription/list?output=json",
        "stream/contents/reading-list?output=json&n=100",
    ) and not _RELEASE_STREAM.fullmatch(path):
        raise ValueError("GReader read operation not allowlisted")
    try:
        async with client.stream(
            "GET",
            greader_root() + path,
            headers=headers,
            follow_redirects=False,
        ) as response:
            if response.status_code != 200:
                raise FreshRSSUnavailable("GReader request refused")
            if response.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
                raise FreshRSSUnavailable("Unexpected GReader media type")
            body = bytearray()
            async for chunk in response.aiter_bytes():
                if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                    raise FreshRSSUnavailable("GReader document exceeds budget")
                body.extend(chunk)
        value = json.loads(body)
        if not isinstance(value, dict):
            raise FreshRSSUnavailable("Unexpected GReader schema")
        return value
    except (httpx.HTTPError, UnicodeError, ValueError, TimeoutError) as exc:
        if isinstance(exc, FreshRSSUnavailable):
            raise
        raise FreshRSSUnavailable("GReader unavailable") from None


def _approved_subscription_ids(subscriptions: object) -> set[str]:
    if not isinstance(subscriptions, list) or len(subscriptions) > 2000:
        raise FreshRSSUnavailable("Invalid subscription inventory")
    approved: set[str] = set()
    for entry in subscriptions:
        if isinstance(entry, dict) and isinstance(entry.get("id"), str) and 0 < len(entry["id"]) <= 512 and _public_https_source(entry.get("url")):
            approved.add(entry["id"])
    if not approved:
        raise FreshRSSUnavailable("No approved public subscriptions")
    return approved


def _safe_article(item: object, approved: set[str]) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    origin = item.get("origin")
    feed_id = origin.get("streamId") if isinstance(origin, dict) else None
    original_id = item.get("id")
    if not isinstance(feed_id, str) or not 1 <= len(feed_id) <= 512 or feed_id not in approved or not isinstance(original_id, str) or not 1 <= len(original_id) <= 1024:
        return None
    title = _plain_text(item.get("title"), 300)
    if not title:
        return None
    excerpt = item.get("summary") or item.get("content") or {}
    summary = _plain_text(excerpt.get("content"), 2000) if isinstance(excerpt, dict) else ""
    opaque_id = hashlib.sha256((feed_id + "\x00" + original_id).encode("utf-8")).hexdigest()
    return {"id": opaque_id, "title": title, "summary": summary, "url": _article_url(item)}


def _article_url(item: dict) -> str:
    """Public HTTPS link of the article (owner request 28/11), or "" when none is safe.

    Only the MCP triage shows it; the classifier and the Cloud publication never use it.
    """
    for key in ("canonical", "alternate"):
        links = item.get(key)
        for link in links if isinstance(links, list) else []:
            href = link.get("href") if isinstance(link, dict) else None
            if isinstance(href, str) and _public_https_source(href):
                return href
    return ""


def _project_recent_public_articles(
    items: object,
    approved: set[str],
    limit: int,
    rotation: int = 0,
) -> list[dict[str, str]]:
    if not isinstance(items, list) or len(items) > 1000 or type(rotation) is not int or not 0 <= rotation < 1000:
        raise FreshRSSUnavailable("Invalid article inventory")
    articles: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items[:100]:
        projected = _safe_article(item, approved)
        if projected is None or projected["id"] in seen:
            continue
        seen.add(projected["id"])
        articles.append(projected)
    if not articles:
        return []
    # GReader lists the newest hundred entries. Rotate the five-article
    # inference budget across all approved entries instead of classifying
    # the same first five on every approved operator run.
    offset = rotation * limit % len(articles)
    return [articles[(offset + index) % len(articles)] for index in range(min(limit, len(articles)))]


async def recent_public_articles(
    client: httpx.AsyncClient,
    *,
    auth: str,
    cf_access_id: str = "",
    cf_access_secret: str = "",
    limit: int = MAX_ARTICLES,
    rotation: int = 0,
) -> list[dict[str, str]]:
    """Return sanitized metadata: public HTTPS article link only, no feed credentials or raw HTML."""
    if type(limit) is not int or not 1 <= limit <= MAX_ARTICLES:
        raise ValueError("Invalid article limit")
    headers = _reader_headers(auth, cf_access_id, cf_access_secret)
    subscription_data = await _read_document(client, "subscription/list?output=json", headers)
    approved = _approved_subscription_ids(subscription_data.get("subscriptions"))
    articles_data = await _read_document(
        client,
        "stream/contents/reading-list?output=json&n=100",
        headers,
    )
    return _project_recent_public_articles(articles_data.get("items"), approved, limit, rotation)


def _reader_headers(auth: str, cf_access_id: str, cf_access_secret: str) -> dict[str, str]:
    if not auth.strip() or "\n" in auth or "\r" in auth:
        raise FreshRSSUnavailable("Dedicated GReader auth not configured")
    if bool(cf_access_id) != bool(cf_access_secret):
        raise FreshRSSUnavailable("Cloudflare service credential pair incomplete")
    headers = {
        "Authorization": "GoogleLogin auth=" + auth,
        "Accept": "application/json",
        "User-Agent": "nabla-fastapi-rss-relevance/1",
    }
    # Access credentials never travel to the plain-HTTP LAN root.
    if cf_access_id and greader_root() == G_READER_ROOT:
        headers["CF-Access-Client-Id"] = cf_access_id
        headers["CF-Access-Client-Secret"] = cf_access_secret
    return headers


@dataclass(frozen=True)
class ReleaseSubscription:
    feed: str
    stream_id: str
    categories: tuple[str, ...]


@dataclass(frozen=True)
class ReleaseStream:
    stream_id: str
    links: tuple[str, ...] = ()
    complete: bool = False
    error: str = ""


@dataclass(frozen=True)
class ReleaseInventory:
    observed_at: datetime
    subscriptions: tuple[ReleaseSubscription, ...] = ()
    streams: tuple[ReleaseStream, ...] = ()
    error: str = ""


def feed_key(url: str) -> str:
    """Canonical identity for GitHub only; never fold publisher/private paths."""
    return url.lower() if _RELEASE_FEED.fullmatch(url) else url


def _release_subscriptions(payload: dict, expected: dict[str, frozenset[str]]) -> tuple[ReleaseSubscription, ...]:
    entries = payload.get("subscriptions")
    if not isinstance(entries, list) or len(entries) > 2000:
        raise FreshRSSUnavailable("Invalid subscription inventory")
    rows = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        url, stream_id = item.get("url"), item.get("id")
        if not isinstance(url, str) or feed_key(url) not in expected:
            continue
        if not isinstance(stream_id, str) or not re.fullmatch(r"feed/[0-9]{1,20}", stream_id):
            raise FreshRSSUnavailable("Invalid release stream identity")
        categories = item.get("categories")
        if not isinstance(categories, list) or len(categories) > 20:
            raise FreshRSSUnavailable("Invalid release categories")
        labels = tuple(sorted({c["label"] for c in categories if isinstance(c, dict) and isinstance(c.get("label"), str)}))
        rows.append(ReleaseSubscription(feed_key(url), stream_id, labels))
    # A stream ID cannot attest two different subscriptions.
    if len({row.stream_id for row in rows}) != len(rows):
        raise FreshRSSUnavailable("Duplicate release stream identity")
    return tuple(rows)


def _release_stream(payload: dict, stream_id: str) -> ReleaseStream:
    items = payload.get("items")
    if not isinstance(items, list) or len(items) > 100:
        return ReleaseStream(stream_id, error="invalid_stream")
    links: set[str] = set()
    for item in items:
        origin = item.get("origin") if isinstance(item, dict) else None
        if not isinstance(origin, dict) or origin.get("streamId") != stream_id:
            return ReleaseStream(stream_id, error="stream_identity_mismatch")
        for key in ("canonical", "alternate"):
            candidates = item.get(key)
            if isinstance(candidates, list):
                for candidate in candidates[:16]:
                    url = candidate.get("href") if isinstance(candidate, dict) else None
                    if isinstance(url, str) and _public_https_source(url):
                        links.add(url)
    continuation = payload.get("continuation")
    if continuation is not None and not isinstance(continuation, str):
        return ReleaseStream(stream_id, error="invalid_stream_continuation")
    return ReleaseStream(stream_id, tuple(sorted(links)), complete=not continuation and len(items) < 100)


def _selected_streams(rows: tuple[ReleaseSubscription, ...], expected: dict[str, frozenset[str]], rotation: int) -> tuple[str, ...]:
    counts: dict[str, int] = {}
    for row in rows:
        counts[row.feed] = counts.get(row.feed, 0) + 1
    # Prefer alert streams; rotate the independent release streams.
    alerts: list[str] = []
    releases: list[str] = []
    for row in rows:
        categories = expected[row.feed]
        if counts[row.feed] != 1 or not categories.intersection(row.categories):
            continue
        (releases if categories == frozenset({"Releases"}) else alerts).append(row.stream_id)
    ordered = sorted(releases)
    slots = max(0, MAX_RELEASE_STREAMS - len(alerts))
    offset = rotation * slots % len(ordered) if ordered else 0
    return tuple((sorted(alerts) + ordered[offset:] + ordered[:offset])[:MAX_RELEASE_STREAMS])


async def _read_release_stream(client: httpx.AsyncClient, stream_id: str, headers: dict[str, str], deadline: float) -> ReleaseStream:
    remaining = deadline - asyncio.get_running_loop().time()
    if remaining <= 0:
        return ReleaseStream(stream_id, error="stream_budget_exhausted")
    try:
        async with asyncio.timeout(remaining):
            payload = await _read_document(client, "stream/contents/" + stream_id + "?output=json&n=100", headers)
            return _release_stream(payload, stream_id)
    except (FreshRSSUnavailable, TimeoutError):
        return ReleaseStream(stream_id, error="stream_unavailable")


async def release_inventory(
    client: httpx.AsyncClient,
    *,
    auth: str,
    expected: dict[str, frozenset[str]],
    cf_access_id: str = "",
    cf_access_secret: str = "",
    rotation: int = 0,
) -> ReleaseInventory:
    """Private, read-only inventory of explicitly mapped release and alert feeds.

    Never fetch an article or a subscription URL directly. GReader does not
    expose the last successful refresh per subscription; consumers must obtain
    that evidence separately. A bounded stream is not a full RSS history.
    """
    now = datetime.now(timezone.utc)
    if type(rotation) is not int or not 0 <= rotation < 1000 or len(expected) > 2000:
        return ReleaseInventory(now, error="invalid_inventory_scope")
    scope = {feed_key(url): categories for url, categories in expected.items()}
    if len(scope) != len(expected):
        return ReleaseInventory(now, error="ambiguous_inventory_scope")
    try:
        headers = _reader_headers(auth, cf_access_id, cf_access_secret)
        deadline = asyncio.get_running_loop().time() + 12
        async with asyncio.timeout(12):
            payload = await _read_document(client, "subscription/list?output=json", headers)
            subscriptions = _release_subscriptions(payload, scope)
    except (FreshRSSUnavailable, TimeoutError):
        return ReleaseInventory(now, error="inventory_unavailable")
    streams = []
    for stream_id in _selected_streams(subscriptions, scope, rotation):
        streams.append(await _read_release_stream(client, stream_id, headers, deadline))
    return ReleaseInventory(now, subscriptions, tuple(streams))
