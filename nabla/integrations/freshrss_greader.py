"""Read-only, bounded FreshRSS GReader fetch for a dedicated service account.

A FreshRSS GoogleLogin token can also write. Deploy the service account with
only approved public subscriptions; this client never calls write endpoints.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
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
    ):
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
    if not auth.strip() or "\n" in auth or "\r" in auth:
        raise FreshRSSUnavailable("Dedicated GReader auth not configured")
    if bool(cf_access_id) != bool(cf_access_secret):
        raise FreshRSSUnavailable("Cloudflare service credential pair incomplete")
    if type(limit) is not int or not 1 <= limit <= MAX_ARTICLES:
        raise ValueError("Invalid article limit")
    headers = {
        "Authorization": "GoogleLogin auth=" + auth,
        "Accept": "application/json",
        "User-Agent": "nabla-fastapi-rss-relevance/1",
    }
    # Access credentials only travel to the Access-protected HTTPS root, never to the plain-HTTP LAN one.
    if cf_access_id and greader_root() == G_READER_ROOT:
        headers["CF-Access-Client-Id"] = cf_access_id
        headers["CF-Access-Client-Secret"] = cf_access_secret
    subscription_data = await _read_document(client, "subscription/list?output=json", headers)
    approved = _approved_subscription_ids(subscription_data.get("subscriptions"))
    articles_data = await _read_document(
        client,
        "stream/contents/reading-list?output=json&n=100",
        headers,
    )
    return _project_recent_public_articles(articles_data.get("items"), approved, limit, rotation)
