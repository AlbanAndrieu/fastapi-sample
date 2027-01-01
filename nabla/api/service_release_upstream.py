"""Private REL-01 upstream collector; the OWNER report will consume it in 4.6.

Only reviewed catalogue feeds select an upstream endpoint. A bounded snapshot
proves publication of specific versions, never lifecycle support or a bot run.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
import xml.etree.ElementTree as ET
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote, unquote, urlsplit

import httpx
from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from nabla.api.service_release_evidence import (
    REVISION,
    ComponentRelease,
    Evidence,
    _parsed_version,
    _vendor_version,
    _version_relation,
)

FEED_ANNOTATION = "albandrieu.com/upstream-release-feed"
_GH_FEED = re.compile(r"https://github\.com/([a-zA-Z0-9-]{1,39})/([a-zA-Z0-9_.-]{1,100})/releases\.atom")
_GARAGE = "https://git.deuxfleurs.fr/Deuxfleurs/garage/releases.rss"
_POSTGRES = "https://www.postgresql.org/versions.rss"
_PG_RELEASE = re.compile(r"https://www\.postgresql\.org/docs/release/([0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,3})?)/")
_PG_DOC_RELEASE = re.compile(r"https://www\.postgresql\.org/docs/([0-9]{1,3})/release-([0-9]{1,3}-[0-9]{1,3}(?:-[0-9]{1,3})?)\.html")
_PAGE_SIZE = 30
_MAX_PAGES = 3
_MAX_BODY = 2 * 1024 * 1024
_MAX_ENTRIES = 200
_MAX_CACHE = 256
_CACHE_TTL = 6 * 3600
_ERROR_TTL = 300
_BATCH_REQUESTS = 24
_BATCH_SECONDS = 12.0
_HTTP_SECONDS = 4.0


@dataclass(frozen=True)
class ReleaseSource:
    kind: str
    feed: str
    endpoint: str
    repository: str = ""


@dataclass(frozen=True)
class PublishedRelease:
    tag: str
    url: str
    published_at: datetime | None = None


@dataclass(frozen=True)
class UpstreamSnapshot:
    observed_at: datetime
    releases: tuple[PublishedRelease, ...] = ()
    complete: bool = False
    error: str = ""


@dataclass(frozen=True)
class UpstreamRequest:
    """One explicitly mapped component; no mapping from a title or deployment slug."""

    component: ComponentRelease
    feed: str | None


@dataclass(frozen=True)
class UpstreamCheck:
    evidence: Evidence
    observed_url: str | None = None
    target_url: str | None = None
    history_complete: bool = False
    publications: tuple[PublishedRelease, ...] = ()


def declared_feed(entity: dict[str, Any], *, entity_ref: str) -> str | None:
    """Read the Compose V2 annotation, not github.com/project-slug."""
    if entity.get("entityRef") != entity_ref:
        return None
    metadata = entity.get("metadata")
    annotations = metadata.get("annotations") if isinstance(metadata, dict) else None
    feed = annotations.get(FEED_ANNOTATION) if isinstance(annotations, dict) else None
    return feed if isinstance(feed, str) else None


def resolve_source(feed: object) -> ReleaseSource | None:
    """No arbitrary URLs, GitHub enterprise guesses, credentials or redirects."""
    if not isinstance(feed, str) or len(feed) > 400:
        return None
    match = _GH_FEED.fullmatch(feed)
    if match and match[2] not in {".", ".."}:
        repo = "/".join(match.groups()).lower()
        return ReleaseSource("github", f"https://github.com/{repo}/releases.atom", f"https://api.github.com/repos/{repo}/releases", repo)
    if feed == _GARAGE:
        return ReleaseSource("garage", feed, feed, "Deuxfleurs/garage")
    if feed == _POSTGRES:
        return ReleaseSource("postgresql", feed, feed)
    return None


def _version_key(tag: str, strategy: str) -> str | None:
    if strategy == "vendor":
        return tag if _vendor_version(tag) else None
    # Compare exact published versions, not a numerically similar build tag.
    return tag.removeprefix("v") if _parsed_version(tag, strategy) is not None else None


def _release_url(url: object, tag: str, *, host: str, repo: str, fold_repo: bool) -> str | None:
    if not isinstance(url, str) or len(url) > 500:
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "https" or parts.netloc != host or parts.query or parts.fragment:
        return None
    path = parts.path.split("/")
    if len(path) != 6 or path[3:5] != ["releases", "tag"]:
        return None
    actual_repo = "/".join(path[1:3])
    if (actual_repo.lower() if fold_repo else actual_repo) != repo or unquote(path[5]) != tag:
        return None
    return f"https://{host}/{repo}/releases/tag/{quote(tag, safe='-._~')}"


def _github_page(body: bytes, source: ReleaseSource, strategy: str) -> tuple[list[PublishedRelease], int]:
    payload = json.loads(body)
    if not isinstance(payload, list) or len(payload) > _PAGE_SIZE:
        raise ValueError("invalid_release_page")
    releases = []
    for item in payload:
        if not isinstance(item, dict) or type(item.get("draft")) is not bool or type(item.get("prerelease")) is not bool:
            raise ValueError("invalid_release_record")
        if item["draft"] or item["prerelease"]:
            continue
        tag = item.get("tag_name")
        published = item.get("published_at")
        if not isinstance(tag, str) or not isinstance(published, str):
            raise ValueError("invalid_release_record")
        stamp = datetime.fromisoformat(published.replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("invalid_release_record")
        if _version_key(tag, strategy) is None:
            continue  # unrelated or non-stable tag; never coerce to a version
        url = _release_url(item.get("html_url"), tag, host="github.com", repo=source.repository, fold_repo=True)
        if url is None:
            raise ValueError("release_identity_mismatch")
        releases.append(PublishedRelease(tag, url, stamp))
    return releases, len(payload)


def _rss_date(value: str) -> datetime | None:
    try:
        stamp = parsedate_to_datetime(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return stamp if stamp.tzinfo is not None else None


def canonical_release(source: ReleaseSource, url: str, strategy: str) -> PublishedRelease | None:
    """Extract only publisher/repository and exact tag from an official release URL."""
    if source.kind == "postgresql" and strategy == "vendor":
        match = _PG_RELEASE.fullmatch(url)
        doc = _PG_DOC_RELEASE.fullmatch(url)
        if match:
            return PublishedRelease(match[1], url)
        if doc and doc[1] == doc[2].split("-")[0]:
            tag = doc[2].replace("-", ".")
            return PublishedRelease(tag, f"https://www.postgresql.org/docs/release/{tag}/")
        return None
    if source.kind == "github" or (source.kind == "garage" and strategy == "semver"):
        tag = unquote(url.rsplit("/", 1)[-1])
        host = "github.com" if source.kind == "github" else "git.deuxfleurs.fr"
        if _version_key(tag, strategy) and (link := _release_url(url, tag, host=host, repo=source.repository, fold_repo=source.kind == "github")):
            return PublishedRelease(tag, link)
    return None


def _publisher_feed(body: bytes, source: ReleaseSource, strategy: str) -> tuple[PublishedRelease, ...]:
    # XML is capped before parsing. Accept UTF-8 only; refuse all DTD/entities.
    content = body.decode("utf-8-sig")
    if "<!DOCTYPE" in content.upper() or "<!ENTITY" in content.upper():
        raise ValueError("invalid_publisher_feed")
    root = SafeET.fromstring(content, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("invalid_publisher_feed")
    items = root.findall("./channel/item")
    if len(items) > _MAX_ENTRIES:
        raise ValueError("publisher_feed_limit")
    releases = []
    for item in items:
        release = canonical_release(source, item.findtext("link", ""), strategy)
        if release:
            releases.append(PublishedRelease(release.tag, release.url, _rss_date(item.findtext("pubDate", ""))))
    return tuple(releases)


class _ReadFailure(Exception):
    pass


class UpstreamCollector:
    """Process-local, shared, bounded cache; no network on import or construction."""

    def __init__(self, *, github_token: str | None = None, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._token = github_token
        self._transport = transport
        self._lock = asyncio.Lock()
        self._cache: OrderedDict[tuple[ReleaseSource, str], tuple[float, UpstreamSnapshot]] = OrderedDict()
        self._github_calls: deque[float] = deque()
        self._github_blocked_until = 0.0
        self._remaining = 0

    def _github_headers(self) -> dict[str, str]:
        current = time.monotonic()
        while self._github_calls and self._github_calls[0] <= current - 3600:
            self._github_calls.popleft()
        if current < self._github_blocked_until or len(self._github_calls) >= (240 if self._token else 40):
            raise _ReadFailure("github_rate_budget_exhausted")
        self._github_calls.append(current)
        headers = {"Accept": "application/vnd.github+json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def _read(self, client: httpx.AsyncClient, source: ReleaseSource, page: int) -> bytes:
        if self._remaining <= 0:
            raise _ReadFailure("batch_budget_exhausted")
        headers = self._github_headers() if source.kind == "github" else {"Accept": "application/rss+xml"}
        params = {"per_page": _PAGE_SIZE, "page": page} if source.kind == "github" else {}
        self._remaining -= 1
        async with client.stream("GET", source.endpoint, params=params, headers=headers, follow_redirects=False) as response:
            if response.status_code in {403, 429}:
                if source.kind == "github":
                    self._github_blocked_until = time.monotonic() + _ERROR_TTL
                raise _ReadFailure(f"http_{response.status_code}")
            if response.status_code != 200:
                raise _ReadFailure(f"http_{response.status_code}")
            data = bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > _MAX_BODY:
                    raise _ReadFailure("response_too_large")
            return bytes(data)

    async def _fetch_snapshot(self, client: httpx.AsyncClient, source: ReleaseSource, strategy: str) -> UpstreamSnapshot:
        if source.kind != "github":
            data = await self._read(client, source, 1)
            return UpstreamSnapshot(datetime.now(timezone.utc), _publisher_feed(data, source, strategy))
        releases: list[PublishedRelease] = []
        complete = False
        for page in range(1, _MAX_PAGES + 1):
            data = await self._read(client, source, page)
            rows, count = _github_page(data, source, strategy)
            releases.extend(rows)
            if count < _PAGE_SIZE:
                complete = True
                break
        return UpstreamSnapshot(datetime.now(timezone.utc), tuple(releases), complete)

    async def _snapshot(self, client: httpx.AsyncClient, source: ReleaseSource, strategy: str, deadline: float) -> UpstreamSnapshot:
        key = (source, strategy)
        now = time.monotonic()
        cached = self._cache.get(key)
        if cached and cached[0] > now:
            self._cache.move_to_end(key)
            return cached[1]
        if self._remaining <= 0 or now >= deadline:
            return UpstreamSnapshot(datetime.now(timezone.utc), error="batch_budget_exhausted")
        # Never renew a stale successful observation when the next request fails.
        try:
            async with asyncio.timeout(deadline - now):
                snapshot = await self._fetch_snapshot(client, source, strategy)
        except _ReadFailure as exc:
            snapshot = UpstreamSnapshot(datetime.now(timezone.utc), error=str(exc))
        except (httpx.HTTPError, TimeoutError):
            snapshot = UpstreamSnapshot(datetime.now(timezone.utc), error="upstream_unreachable")
        except (ValueError, ET.ParseError, DefusedXmlException, RecursionError):
            snapshot = UpstreamSnapshot(datetime.now(timezone.utc), error="invalid_upstream_payload")
        if snapshot.error not in {"batch_budget_exhausted", "github_rate_budget_exhausted"}:
            self._cache[key] = (time.monotonic() + (_ERROR_TTL if snapshot.error else _CACHE_TTL), snapshot)
            self._cache.move_to_end(key)
            while len(self._cache) > _MAX_CACHE:
                self._cache.popitem(last=False)
        return snapshot

    async def collect(self, requests: tuple[UpstreamRequest, ...], *, catalog_revision: str) -> tuple[UpstreamCheck, ...]:
        """One shared batch, preserving the caller's component order and revision."""
        async with self._lock:
            self._remaining = _BATCH_REQUESTS
            deadline = time.monotonic() + _BATCH_SECONDS
            results = []
            async with httpx.AsyncClient(timeout=_HTTP_SECONDS, transport=self._transport, follow_redirects=False) as client:
                for request in requests:
                    row = request.component
                    source = resolve_source(request.feed)
                    error = ""
                    if not REVISION.fullmatch(catalog_revision) or row.catalog_revision != catalog_revision:
                        error = "catalog_revision_mismatch"
                    elif source is None:
                        error = "upstream_source_missing" if not request.feed else "upstream_source_unsupported"
                    elif _version_relation(row.observed_version, row.policy) is None:
                        error = "version_or_policy_unverified"
                    elif (source.kind == "postgresql" and row.policy.strategy != "vendor") or (source.kind == "garage" and row.policy.strategy != "semver"):
                        error = "publisher_strategy_unsupported"
                    snapshot = (
                        UpstreamSnapshot(datetime.now(timezone.utc), error=error)
                        if error or source is None
                        else await self._snapshot(client, source, row.policy.strategy, deadline)
                    )
                    results.append(_project(row, source, snapshot))
            return tuple(results)


def _project(row: ComponentRelease, source: ReleaseSource | None, snapshot: UpstreamSnapshot) -> UpstreamCheck:
    error = snapshot.error
    observed_url = target_url = None
    if not error:
        strategy = row.policy.strategy
        observed = _version_key(row.observed_version, strategy)
        target = _version_key(row.policy.target, strategy)
        observed_links = {item.url for item in snapshot.releases if _version_key(item.tag, strategy) == observed}
        target_links = {item.url for item in snapshot.releases if _version_key(item.tag, strategy) == target}
        if len(observed_links) > 1 or len(target_links) > 1:
            error = "published_version_ambiguous"
        elif not observed_links or not target_links:
            error = "published_version_missing" if snapshot.complete else "release_history_incomplete"
        else:
            observed_url, target_url = next(iter(observed_links)), next(iter(target_links))
    evidence = Evidence(
        "upstream",
        row.component,
        row.entity_ref,
        row.product,
        row.catalog_revision,
        snapshot.observed_at,
        source.feed if source else "catalogue-v2",
        "error" if error else "ok",
        error or "observed_and_target_published",
    )
    return UpstreamCheck(evidence, observed_url, target_url, snapshot.complete, snapshot.releases)
