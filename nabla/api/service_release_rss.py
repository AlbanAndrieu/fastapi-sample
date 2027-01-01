"""Private REL-01 correlation of GReader, upstream publications and OpenCVE.

The caller supplies revision-verified catalogue/producer receipts (4.6/4.8).
GReader alone cannot attest a successful feed refresh. A CVE digest is not a
structured applicability/fix assessment. Neither fact is inferred from titles.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from nabla.api.service_release_evidence import AGES, CVE, REVISION, Advisory, ComponentRelease, Evidence
from nabla.api.service_release_upstream import ReleaseSource, UpstreamCheck, UpstreamRequest, canonical_release, resolve_source
from nabla.integrations.freshrss_greader import ReleaseInventory, ReleaseStream, feed_key

RELEASE_CATEGORIES = frozenset({"Releases"})
ALERT_CATEGORIES = frozenset({"Alertes sécurité", "OpenCVE"})
LOOKBACK = timedelta(days=7)
CONVERGENCE = timedelta(hours=6)
_MAX_OPML = 1_500_000
_MAX_NOTICES = 500
_CVE_URL = "https://app.opencve.io/cve/"


@dataclass(frozen=True)
class ReleaseManifest:
    catalog_revision: str
    feeds: frozenset[str]


@dataclass(frozen=True)
class FeedRefreshProof:
    """Trusted collector receipt, not the timestamp of the most recent article."""

    feed: str
    catalog_revision: str
    checked_at: datetime
    last_success_at: datetime
    status: str
    covered_since: datetime | None = None


@dataclass(frozen=True)
class RSSCheck:
    evidence: Evidence
    feed: str | None = None
    missing: tuple[str, ...] = ()
    converging: tuple[str, ...] = ()


@dataclass(frozen=True)
class OpenCVEReceipt:
    """Producer attestation scoped to one exact product and running version.

    The current Compose RSS digest cannot provide this complete receipt. Its
    authenticated structured producer handoff is a runtime acceptance gate.
    """

    catalog_revision: str
    product: str
    observed_version: str
    notification_feed: str
    observed_at: datetime
    status: str
    complete: bool
    advisories: tuple[Advisory, ...] = ()


@dataclass(frozen=True)
class OpenCVECheck:
    evidence: Evidence
    advisories: tuple[Advisory, ...] = ()


def release_manifest(content: bytes, *, catalog_revision: str) -> ReleaseManifest:
    """Read the reviewed Releases OPML, not a local FreshRSS export or alerts OPML."""
    if len(content) > _MAX_OPML or not REVISION.fullmatch(catalog_revision):
        raise ValueError("invalid_release_manifest")
    try:
        root = SafeET.fromstring(content, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (ET.ParseError, DefusedXmlException, ValueError) as exc:
        raise ValueError("invalid_release_manifest") from exc
    if root.tag != "opml" or root.findtext("head/title") != "Releases":
        raise ValueError("invalid_release_manifest")
    feeds = []
    for outline in root.findall(".//outline"):
        source = resolve_source(outline.get("xmlUrl"))
        if source:
            feeds.append(source.feed)
    if len(set(feeds)) != len(feeds):
        raise ValueError("duplicate_release_manifest_feed")
    return ReleaseManifest(catalog_revision, frozenset(feeds))


def notification_feed_valid(feed: str) -> bool:
    """Match only an explicitly received notification feed; never fetch this URL.

    It may be a private HTTPS/HTTP endpoint reachable by FreshRSS, but the
    software's GitHub Releases (or any known publisher release feed) cannot
    serve as the advisory channel.
    """
    if not feed or len(feed) > 500 or resolve_source(feed):
        return False
    try:
        parts = urlsplit(feed)
        return bool(parts.scheme in {"http", "https"} and parts.hostname and not (parts.username or parts.password or parts.query or parts.fragment))
    except ValueError:
        return False


def inventory_scope(requests: tuple[UpstreamRequest, ...], *, notification_feed: str | None = None) -> dict[str, frozenset[str]]:
    """One read per canonical release feed, regardless of component count."""
    scope = {source.feed: RELEASE_CATEGORIES for request in requests if (source := resolve_source(request.feed))}
    if notification_feed and notification_feed_valid(notification_feed):
        scope[notification_feed] = ALERT_CATEGORIES
    return scope


def _fresh(stamp: datetime, now: datetime, max_age: timedelta) -> bool:
    return stamp.tzinfo is not None and now.tzinfo is not None and timedelta(0) <= now - stamp <= max_age


def _evidence(row: ComponentRelease, axis: str, now: datetime, error: str, *, checked_at: datetime | None = None, reason: str = "") -> Evidence:
    return Evidence(
        axis,
        row.component,
        row.entity_ref,
        row.product,
        row.catalog_revision,
        checked_at or now,
        "freshrss:greader" if axis == "freshrss" else "opencve:verified-receipt",
        "error" if error else "ok",
        error or reason,
    )


def _stream_for(inventory: ReleaseInventory, feed: str, categories: frozenset[str], now: datetime, age: timedelta) -> tuple[ReleaseStream | None, str]:
    if inventory.error:
        return None, "rss_inventory_unavailable"
    if not _fresh(inventory.observed_at, now, age):
        return None, "rss_inventory_stale"
    matches = [subscription for subscription in inventory.subscriptions if subscription.feed == feed_key(feed)]
    if not matches:
        return None, "rss_subscription_missing"
    if len(matches) != 1:
        return None, "rss_subscription_ambiguous"
    if not categories.intersection(matches[0].categories):
        return None, "rss_subscription_wrong_category"
    streams = [stream for stream in inventory.streams if stream.stream_id == matches[0].stream_id]
    if len(streams) != 1:
        return None, "rss_stream_unobserved" if not streams else "rss_stream_ambiguous"
    if streams[0].error:
        return None, "rss_" + streams[0].error
    return streams[0], ""


def _refresh_error(proof: FeedRefreshProof | None, feed: str, revision: str, now: datetime, age: timedelta) -> str:
    if proof is None:
        return "rss_refresh_unverified"
    if feed_key(proof.feed) != feed_key(feed) or proof.catalog_revision != revision:
        return "rss_refresh_identity_mismatch"
    if proof.status != "success":
        return "rss_refresh_failed"
    if not _fresh(proof.checked_at, now, age) or not _fresh(proof.last_success_at, now, age) or proof.last_success_at > proof.checked_at:
        return "rss_refresh_stale"
    return ""


def _upstream_error(row: ComponentRelease, source: ReleaseSource, upstream: UpstreamCheck | None, now: datetime) -> str:
    if upstream is None:
        return "upstream_unverified"
    evidence = upstream.evidence
    if (evidence.axis, evidence.entity_ref, evidence.component, evidence.product, evidence.catalog_revision, evidence.source) != (
        "upstream",
        row.entity_ref,
        row.component,
        row.product,
        row.catalog_revision,
        source.feed,
    ):
        return "upstream_identity_mismatch"
    if evidence.status != "ok" or not _fresh(evidence.observed_at, now, AGES["upstream"]):
        return "upstream_unverified"
    if not upstream.publications or (source.kind == "github" and not upstream.history_complete):
        return "upstream_history_incomplete"
    return ""


def _release_events(source: ReleaseSource, strategy: str, stream: ReleaseStream, upstream: UpstreamCheck, now: datetime) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    present = {release.url for url in stream.links if (release := canonical_release(source, url, strategy))}
    missing, converging = set(), set()
    for release in upstream.publications:
        canonical = canonical_release(source, release.url, strategy)
        if canonical is None or canonical.tag != release.tag or canonical.url != release.url:
            return "upstream_release_identity_mismatch", (), ()
        stamp = release.published_at
        if stamp is None or stamp.tzinfo is None or stamp > now:
            return "upstream_release_timing_unverified", (), ()
        if now - stamp > LOOKBACK or release.url in present:
            continue
        if now - stamp <= CONVERGENCE:
            converging.add(release.url)
        else:
            missing.add(release.url)
    error = ("rss_release_missing" if stream.complete else "rss_history_incomplete") if missing else ""
    return error, tuple(sorted(missing)), tuple(sorted(converging))


def check_release_rss(
    request: UpstreamRequest,
    *,
    catalog_revision: str,
    manifest: ReleaseManifest | None,
    inventory: ReleaseInventory,
    refresh: FeedRefreshProof | None,
    upstream: UpstreamCheck | None,
    now: datetime,
) -> RSSCheck:
    """One component's four-layer proof; no subscription or release is guessed."""
    row = request.component
    source = resolve_source(request.feed)
    feed = source.feed if source else None

    def failure(reason: str) -> RSSCheck:
        return RSSCheck(_evidence(row, "freshrss", now, reason), feed)

    if not REVISION.fullmatch(catalog_revision) or row.catalog_revision != catalog_revision:
        return failure("catalog_revision_mismatch")
    if source is None:
        return failure("rss_source_unmapped" if not request.feed else "rss_source_unsupported")
    if manifest is None or manifest.catalog_revision != catalog_revision:
        return failure("rss_manifest_unverified")
    if source.feed not in manifest.feeds:
        return failure("rss_manifest_feed_missing")
    stream, error = _stream_for(inventory, source.feed, RELEASE_CATEGORIES, now, AGES["freshrss"])
    if error or stream is None:
        return failure(error or "rss_stream_unobserved")
    error = _refresh_error(refresh, source.feed, catalog_revision, now, AGES["freshrss"])
    if error or refresh is None:
        return failure(error or "rss_refresh_unverified")
    if refresh.covered_since is None or refresh.covered_since.tzinfo is None or refresh.covered_since > now - LOOKBACK:
        return failure("rss_retention_unverified")
    error = _upstream_error(row, source, upstream, now)
    if error or upstream is None:
        return failure(error or "upstream_unverified")
    error, missing, converging = _release_events(source, row.policy.strategy, stream, upstream, now)
    stamp = min(inventory.observed_at, refresh.checked_at, refresh.last_success_at, upstream.evidence.observed_at)
    evidence = _evidence(row, "freshrss", now, error, checked_at=stamp, reason="rss_converging" if converging else "rss_release_coverage_verified")
    return RSSCheck(evidence, feed, missing, converging)


def rss_coverage(checks: tuple[RSSCheck, ...]) -> dict[str, object]:
    """Unique products/feeds vs impacted entities; no raw subscription content."""
    entities: dict[str, bool] = {}
    for check in checks:
        ref = check.evidence.entity_ref
        entities[ref] = entities.get(ref, True) and check.evidence.status == "ok"
    return {
        "expectedComponents": len(checks),
        "expectedServices": len(entities),
        "expectedProducts": len({check.evidence.product for check in checks}),
        "expectedFeeds": len({check.feed for check in checks if check.feed}),
        "coveredServices": sum(entities.values()),
        "affectedServices": sorted(ref for ref, covered in entities.items() if not covered),
        "reasons": dict(Counter(check.evidence.reason for check in checks if check.evidence.status != "ok")),
    }


def _verified_notices(receipt: OpenCVEReceipt, row: ComponentRelease) -> tuple[tuple[Advisory, ...], str]:
    if len(receipt.advisories) > _MAX_NOTICES:
        return (), "opencve_notice_limit"
    notices: dict[str, Advisory] = {}
    ambiguous: set[str] = set()
    error = ""
    for notice in receipt.advisories:
        if notice.product != row.product or notice.observed_version != row.observed_version:
            continue
        if not CVE.fullmatch(notice.cve) or notice.source != _CVE_URL + notice.cve or type(notice.applicable) is not bool or type(notice.fix_verified) is not bool:
            error = "opencve_notice_unverified"
            continue
        if notice.cve in notices and notices[notice.cve] != notice:
            error = "opencve_notice_ambiguous"
            ambiguous.add(notice.cve)
            continue
        notices[notice.cve] = notice
    return tuple(notices[key] for key in sorted(notices) if key not in ambiguous), error


def _receipt_error(receipt: OpenCVEReceipt | None, row: ComponentRelease, catalog_revision: str, feed: str, now: datetime) -> str:
    if not REVISION.fullmatch(catalog_revision) or row.catalog_revision != catalog_revision:
        return "catalog_revision_mismatch"
    if receipt is None:
        return "opencve_receipt_missing"
    if (receipt.catalog_revision, receipt.product, receipt.observed_version, receipt.notification_feed) != (
        catalog_revision,
        row.product,
        row.observed_version,
        feed,
    ):
        return "opencve_identity_mismatch"
    if not _fresh(receipt.observed_at, now, AGES["opencve"]):
        return "opencve_receipt_stale"
    return ""


def _alert_stream_error(inventory: ReleaseInventory, feed: str, refresh: FeedRefreshProof | None, revision: str, notices: tuple[Advisory, ...], now: datetime) -> str:
    stream, error = _stream_for(inventory, feed, ALERT_CATEGORIES, now, AGES["opencve"])
    if error or stream is None:
        return error or "rss_stream_unobserved"
    error = _refresh_error(refresh, feed, revision, now, AGES["opencve"])
    if error:
        return error
    if any(notice.source not in stream.links for notice in notices if notice.applicable):
        return "opencve_notification_missing" if stream.complete else "opencve_notification_history_incomplete"
    return ""


def check_opencve(
    row: ComponentRelease,
    *,
    catalog_revision: str,
    notification_feed: str | None,
    inventory: ReleaseInventory,
    refresh: FeedRefreshProof | None,
    receipt: OpenCVEReceipt | None,
    now: datetime,
) -> OpenCVECheck:
    """Retain verified critical notices even if RSS/coverage subsequently fails."""
    if not notification_feed or not notification_feed_valid(notification_feed):
        return OpenCVECheck(_evidence(row, "opencve", now, "opencve_notification_source_unverified"))
    error = _receipt_error(receipt, row, catalog_revision, notification_feed, now)
    if error or receipt is None:
        return OpenCVECheck(_evidence(row, "opencve", now, error or "opencve_receipt_missing"))
    notices, error = _verified_notices(receipt, row)
    if receipt.status != "success" or receipt.complete is not True:
        error = error or "opencve_coverage_incomplete"
    error = error or _alert_stream_error(inventory, notification_feed, refresh, catalog_revision, notices, now)
    stamp = min(receipt.observed_at, inventory.observed_at, refresh.checked_at, refresh.last_success_at) if not error and refresh else now
    return OpenCVECheck(_evidence(row, "opencve", now, error, checked_at=stamp, reason="opencve_coverage_verified"), notices)
