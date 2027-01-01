"""Private REL-01 RSS/OpenCVE projections; no LAN, credentials or live HTTP."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


with patch.dict(sys.modules):
    model = _load("nabla.api.service_release_evidence", "nabla/api/service_release_evidence.py")
    upstream = _load("nabla.api.service_release_upstream", "nabla/api/service_release_upstream.py")
    reader = _load("nabla.integrations.freshrss_greader", "nabla/integrations/freshrss_greader.py")
    rss = _load("release_rss_contract", "nabla/api/service_release_rss.py")

NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)
REV = "sha256:" + "a" * 64
FEED = "https://github.com/publisher/product/releases.atom"
NOTIFICATIONS = "https://private.example.test/alerts/opencve.xml"
VERSION_LINK = "https://github.com/publisher/product/releases/tag/v2.2.0"
CVE = "CVE-2026-1234"
CVE_LINK = "https://app.opencve.io/cve/" + CVE


def component(ref="component:default/product"):
    checks = tuple(model.Evidence(axis, "web", ref, "publisher/product", REV, NOW, "fixture", "ok") for axis in model.AGES)
    return model.ComponentRelease(
        ref,
        "web",
        REV,
        "publisher/product",
        "2.1.0",
        "2.1.0",
        model.VersionPolicy("semver", "maintained_lts", "2.2.0", "maintained"),
        checks,
    )


def upstream_check(row, *, published=NOW - timedelta(days=8), complete=True):
    evidence = model.Evidence("upstream", row.component, row.entity_ref, row.product, REV, NOW, FEED, "ok")
    publications = (upstream.PublishedRelease("v2.2.0", VERSION_LINK, published),)
    return upstream.UpstreamCheck(evidence, target_url=VERSION_LINK, history_complete=complete, publications=publications)


def inventory(*links, feed=FEED, categories=("Releases",), complete=True):
    return reader.ReleaseInventory(
        NOW,
        (reader.ReleaseSubscription(feed, "feed/42", categories),),
        (reader.ReleaseStream("feed/42", links, complete),),
    )


def refresh(feed=FEED):
    return rss.FeedRefreshProof(feed, REV, NOW, NOW, "success", NOW - timedelta(days=8))


def manifest(*feeds):
    content = "<opml><head><title>Releases</title></head><body>" + "".join(f'<outline xmlUrl="{feed}" />' for feed in feeds) + "</body></opml>"
    return rss.release_manifest(content.encode(), catalog_revision=REV)


def notice(row, **changes):
    return replace(model.Advisory(CVE, row.product, row.observed_version, "CRITICAL", True, "2.1.1", True, source=CVE_LINK), **changes)


def receipt(row, *notices, complete=True):
    return rss.OpenCVEReceipt(REV, row.product, row.observed_version, NOTIFICATIONS, NOW, "success", complete, notices)


class RSSContract(unittest.TestCase):
    def check(self, row=None, **changes):
        row = row or component()
        kwargs = {
            "catalog_revision": REV,
            "manifest": manifest(FEED),
            "inventory": inventory(),
            "refresh": refresh(),
            "upstream": upstream_check(row),
            "now": NOW,
        }
        kwargs.update(changes)
        return rss.check_release_rss(upstream.UpstreamRequest(row, FEED), **kwargs)

    def test_quiet_feed_and_deduplication_across_services(self):
        row = component()
        other = component("component:default/other")
        checks = (self.check(row), self.check(other))
        self.assertTrue(all(check.evidence.status == "ok" for check in checks))
        scope = rss.inventory_scope((upstream.UpstreamRequest(row, FEED), upstream.UpstreamRequest(other, "https://github.com/Publisher/Product/releases.atom")))
        self.assertEqual(scope, {FEED: rss.RELEASE_CATEGORIES})
        coverage = rss.rss_coverage(checks)
        self.assertEqual(coverage["expectedFeeds"], 1)
        self.assertEqual(coverage["expectedProducts"], 1)
        self.assertEqual(coverage["coveredServices"], 2)

    def test_manifest_subscription_category_and_revision_are_independent(self):
        for changes, reason in (
            ({"manifest": manifest()}, "rss_manifest_feed_missing"),
            ({"manifest": None}, "rss_manifest_unverified"),
            ({"inventory": reader.ReleaseInventory(NOW)}, "rss_subscription_missing"),
            ({"inventory": inventory(categories=("News",))}, "rss_subscription_wrong_category"),
            ({"catalog_revision": "sha256:" + "b" * 64}, "catalog_revision_mismatch"),
            ({"inventory": replace(inventory(), error="inventory_unavailable")}, "rss_inventory_unavailable"),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(self.check(**changes).evidence.reason, reason)

    def test_duplicate_subscription_and_unread_stream(self):
        duplicate = replace(
            inventory(),
            subscriptions=(
                reader.ReleaseSubscription(FEED, "feed/42", ("Releases",)),
                reader.ReleaseSubscription(FEED, "feed/43", ("Releases",)),
            ),
        )
        self.assertEqual(self.check(inventory=duplicate).evidence.reason, "rss_subscription_ambiguous")
        self.assertEqual(self.check(inventory=replace(inventory(), streams=())).evidence.reason, "rss_stream_unobserved")

    def test_freshness_requires_successful_collection_not_article_date(self):
        for proof, reason in (
            (None, "rss_refresh_unverified"),
            (replace(refresh(), status="error"), "rss_refresh_failed"),
            (replace(refresh(), last_success_at=NOW - timedelta(days=2)), "rss_refresh_stale"),
            (replace(refresh(), covered_since=NOW), "rss_retention_unverified"),
            (replace(refresh(), catalog_revision="sha256:" + "b" * 64), "rss_refresh_identity_mismatch"),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(self.check(refresh=proof, inventory=inventory(VERSION_LINK)).evidence.reason, reason)

    def test_release_lag_grace_wrong_repository_and_truncated_stream(self):
        row = component()
        late = upstream_check(row, published=NOW - timedelta(hours=8))
        divergence = self.check(row, upstream=late)
        self.assertEqual(divergence.evidence.reason, "rss_release_missing")
        self.assertEqual(divergence.missing, (VERSION_LINK,))
        other = "https://github.com/other/product/releases/tag/v2.2.0"
        self.assertEqual(self.check(row, upstream=late, inventory=inventory(other)).evidence.reason, "rss_release_missing")
        self.assertEqual(self.check(row, upstream=late, inventory=inventory(complete=False)).evidence.reason, "rss_history_incomplete")
        success = self.check(row, upstream=late, inventory=inventory("https://github.com/Publisher/Product/releases/tag/v2.2.0"))
        self.assertEqual(success.evidence.status, "ok")
        recent = self.check(row, upstream=upstream_check(row, published=NOW - timedelta(hours=1)))
        self.assertEqual(recent.evidence.reason, "rss_converging")
        self.assertEqual(recent.converging, (VERSION_LINK,))

    def test_incomplete_upstream_and_unknown_publication_time_never_green(self):
        row = component()
        self.assertEqual(self.check(row, upstream=upstream_check(row, complete=False)).evidence.reason, "upstream_history_incomplete")
        self.assertEqual(self.check(row, upstream=upstream_check(row, published=None)).evidence.reason, "upstream_release_timing_unverified")
        wrong = replace(upstream_check(row), evidence=replace(upstream_check(row).evidence, source="https://github.com/other/product/releases.atom"))
        self.assertEqual(self.check(row, upstream=wrong).evidence.reason, "upstream_identity_mismatch")
        forged = replace(upstream_check(row), publications=(upstream.PublishedRelease("v2.2.0", "https://unrelated.example.test/patch", NOW),))
        self.assertEqual(self.check(row, upstream=forged).evidence.reason, "upstream_release_identity_mismatch")

    def test_opml_duplicate_wrong_category_and_xml_attack_rejected(self):
        for content in (
            b"<opml><head><title>Alertes</title></head><body/></opml>",
            b'<!DOCTYPE opml [<!ENTITY x SYSTEM "file:///etc/passwd">]><opml>&x;</opml>',
            b'<opml><head><title>Releases</title></head><body><outline xmlUrl="https://github.com/publisher/product/releases.atom"/><outline xmlUrl="https://github.com/Publisher/Product/releases.atom"/></body></opml>',
        ):
            with self.assertRaises(ValueError):
                rss.release_manifest(content, catalog_revision=REV)

    def opencve(self, row, **changes):
        kwargs = {
            "catalog_revision": REV,
            "notification_feed": NOTIFICATIONS,
            "inventory": inventory(CVE_LINK, feed=NOTIFICATIONS, categories=("Alertes sécurité",)),
            "refresh": refresh(NOTIFICATIONS),
            "receipt": receipt(row, notice(row)),
            "now": NOW,
        }
        kwargs.update(changes)
        return rss.check_opencve(row, **kwargs)

    def test_real_opencve_notice_critical_and_critical_retained_under_failure(self):
        row = component()
        for result, state in (
            (self.opencve(row), "critical"),
            (self.opencve(row, refresh=None), "fail"),
            (self.opencve(row, receipt=receipt(row, notice(row, fix_verified=False))), "fail"),
        ):
            checks = tuple(result.evidence if check.axis == "opencve" else check for check in row.evidence)
            verdict = model.evaluate_component(replace(row, evidence=checks, advisories=result.advisories), now=NOW)
            self.assertEqual(verdict.state, state)
            self.assertEqual([advisory.cve for advisory in verdict.critical_advisories], [CVE])

    def test_digest_or_software_release_feed_is_not_advisory_evidence(self):
        row = component()
        software = "https://github.com/opencve/opencve/releases.atom"
        self.assertEqual(self.opencve(row, notification_feed=software).evidence.reason, "opencve_notification_source_unverified")
        self.assertEqual(self.opencve(row, receipt=None).evidence.reason, "opencve_receipt_missing")
        self.assertEqual(self.opencve(row, receipt=receipt(row, complete=False)).evidence.reason, "opencve_coverage_incomplete")
        self.assertEqual(self.opencve(row, inventory=inventory(feed=NOTIFICATIONS, categories=("OpenCVE",))).evidence.reason, "opencve_notification_missing")

    def test_other_product_already_fixed_and_ambiguous_receipt(self):
        row = component()
        result = self.opencve(row, receipt=receipt(row, notice(row, product="other"), notice(row, applicable=False)))
        checks = tuple(result.evidence if check.axis == "opencve" else check for check in row.evidence)
        self.assertEqual(model.evaluate_component(replace(row, evidence=checks, advisories=result.advisories), now=NOW).state, "ok")
        self.assertEqual(self.opencve(row, receipt=replace(receipt(row), observed_version="2.0.0")).evidence.reason, "opencve_identity_mismatch")
        self.assertEqual(self.opencve(row, receipt=receipt(row, notice(row, applicable=None))).evidence.reason, "opencve_notice_unverified")
        self.assertEqual(self.opencve(row, receipt=receipt(row, notice(row), notice(row, fixed_version="2.1.2"))).evidence.reason, "opencve_notice_ambiguous")


class ReaderContract(unittest.IsolatedAsyncioTestCase):
    async def test_only_mapped_numeric_streams_read_and_duplicate_links_deduplicated(self):
        calls = []

        def handler(req):
            calls.append(req.url.path)
            self.assertEqual(req.method, "GET")
            if req.url.path.endswith("/subscription/list"):
                return httpx.Response(
                    200,
                    json={
                        "subscriptions": [
                            {"id": "feed/42", "url": FEED, "categories": [{"label": "Releases"}]},
                            {"id": "feed/43", "url": NOTIFICATIONS, "categories": [{"label": "OpenCVE"}]},
                            {"id": "feed/44", "url": "https://unrelated.example.test/rss", "categories": [{"label": "Releases"}]},
                        ],
                    },
                )
            sid = "feed/" + req.url.path.rsplit("/", 1)[-1]
            link = CVE_LINK if sid == "feed/43" else VERSION_LINK
            item = {"origin": {"streamId": sid}, "alternate": [{"href": link}], "title": "Ignored <script>"}
            return httpx.Response(200, json={"items": [item, item]})

        scope = rss.inventory_scope((upstream.UpstreamRequest(component(), FEED),), notification_feed=NOTIFICATIONS)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await reader.release_inventory(client, auth="fixture", expected=scope)
        self.assertEqual(len(result.subscriptions), 2)
        self.assertEqual([stream.links for stream in result.streams], [(CVE_LINK,), (VERSION_LINK,)])
        self.assertEqual(len(calls), 3)
        self.assertTrue(calls[1].endswith("feed/43"))

    async def test_auth_failure_and_wrong_origin_not_silent(self):
        scope = {FEED: rss.RELEASE_CATEGORIES}
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(403))) as client:
            denied = await reader.release_inventory(client, auth="fixture", expected=scope)
        self.assertEqual(denied.error, "inventory_unavailable")

        def handler(req):
            if req.url.path.endswith("/subscription/list"):
                return httpx.Response(200, json={"subscriptions": [{"id": "feed/42", "url": FEED, "categories": [{"label": "Releases"}]}]})
            return httpx.Response(200, json={"items": [{"origin": {"streamId": "feed/999"}}]})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await reader.release_inventory(client, auth="fixture", expected=scope)
        self.assertEqual(result.streams[0].error, "stream_identity_mismatch")

    async def test_stream_rotation_never_starves_last_release_with_alerts(self):
        expected = {NOTIFICATIONS: rss.ALERT_CATEGORIES}
        subs = [reader.ReleaseSubscription(NOTIFICATIONS, "feed/999", ("OpenCVE",))]
        for i in range(reader.MAX_RELEASE_STREAMS):
            url = f"https://github.com/publisher/product{i}/releases.atom"
            expected[url] = rss.RELEASE_CATEGORIES
            subs.append(reader.ReleaseSubscription(url, f"feed/{i}", ("Releases",)))
        first = reader._selected_streams(tuple(subs), expected, 0)
        second = reader._selected_streams(tuple(subs), expected, 1)
        self.assertEqual(len(set(first + second)), len(subs))
        self.assertEqual(first[0], "feed/999")
        self.assertEqual(second[0], "feed/999")


if __name__ == "__main__":
    unittest.main()
