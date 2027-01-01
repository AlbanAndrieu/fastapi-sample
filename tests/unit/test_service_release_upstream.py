"""REL-01 upstream contracts: real HTTP client, mocked transport, zero live requests."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import httpx

API = Path(__file__).resolve().parents[2] / "nabla/api"


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, API / filename)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# Standalone execution without booting FastAPI, Redis or the ORM.
with patch.dict(sys.modules):
    evidence = _load("nabla.api.service_release_evidence", "service_release_evidence.py")
    upstream = _load("release_upstream_contract", "service_release_upstream.py")

REV = "sha256:" + "a" * 64
FEED = "https://github.com/Publisher/Product/releases.atom"


def request(observed="2.1.0", target="2.2.0", *, strategy="semver", feed=FEED, ref="component:default/product"):
    row = evidence.ComponentRelease(
        ref,
        "web",
        REV,
        "publisher/product",
        observed,
        observed,
        evidence.VersionPolicy(strategy, "maintained_lts", target, "maintained"),
        (),
    )
    return upstream.UpstreamRequest(row, feed)


def release(tag, **extra):
    return {
        "tag_name": tag,
        "html_url": f"https://github.com/Publisher/Product/releases/tag/{tag}",
        "published_at": "2026-12-30T12:00:00Z",
        "draft": False,
        "prerelease": False,
        **extra,
    }


class UpstreamContract(unittest.IsolatedAsyncioTestCase):
    def collector(self, handler, **kwargs):
        return upstream.UpstreamCollector(transport=httpx.MockTransport(handler), **kwargs)

    async def check(self, collector, *rows, revision=REV):
        return await collector.collect(rows, catalog_revision=revision)

    async def test_source_only_from_verified_entity_annotation(self):
        entity = {"entityRef": "component:default/product", "metadata": {"annotations": {"github.com/project-slug": "AlbanAndrieu/nabla-compose"}}}
        self.assertIsNone(upstream.declared_feed(entity, entity_ref=entity["entityRef"]))
        entity["metadata"]["annotations"][upstream.FEED_ANNOTATION] = FEED
        self.assertEqual(upstream.declared_feed(entity, entity_ref=entity["entityRef"]), FEED)
        self.assertIsNone(upstream.declared_feed(entity, entity_ref="other"))
        source = upstream.resolve_source(FEED)
        self.assertEqual(source.endpoint, "https://api.github.com/repos/publisher/product/releases")
        for bad in (
            FEED + "?x=1",
            FEED + "#fragment",
            "http://github.com/a/b/releases.atom",
            "https://github.com@localhost/a/b/releases.atom",
            "https://github.com/a/../releases.atom",
            "https://github.com:443/a/b/releases.atom",
        ):
            self.assertIsNone(upstream.resolve_source(bad))

    async def test_published_versions_and_shared_cache(self):
        calls = []

        def handler(req):
            calls.append(req)
            return httpx.Response(200, json=[release("v2.2.0"), release("v2.1.0")])

        collector = self.collector(handler)
        first, second = await self.check(
            collector,
            request(),
            request(feed=FEED.lower(), ref="component:default/other"),
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(first.evidence.status, "ok")
        self.assertEqual(first.target_url, "https://github.com/publisher/product/releases/tag/v2.2.0")
        self.assertEqual(first.evidence.observed_at, second.evidence.observed_at)
        self.assertNotEqual(first.evidence.entity_ref, second.evidence.entity_ref)
        (again,) = await self.check(collector, request())
        self.assertEqual(again, first)
        self.assertEqual(len(calls), 1)

    async def test_draft_prerelease_and_atypical_tags_are_not_version_proof(self):
        collector = self.collector(
            lambda _: httpx.Response(
                200,
                json=[
                    release("v2.1.0"),
                    release("v2.2.0", draft=True),
                    release("v2.2.0", prerelease=True),
                    release("2.2.0-rc.1"),
                    release("product-2.2.0"),
                ],
            ),
        )
        (result,) = await self.check(collector, request())
        self.assertEqual(result.evidence.reason, "published_version_missing")
        self.assertIsNone(result.target_url)
        (invalid,) = await self.check(collector, request(observed="latest"))
        self.assertEqual(invalid.evidence.reason, "version_or_policy_unverified")

    async def test_pagination_and_history_bound(self):
        pages = []

        def handler(req):
            page = int(req.url.params["page"])
            pages.append(page)
            if page == 1:
                return httpx.Response(200, json=[release(f"v3.0.{i}") for i in range(upstream._PAGE_SIZE)])
            return httpx.Response(200, json=[release("v2.2.0"), release("v2.1.0")])

        (verified,) = await self.check(self.collector(handler), request())
        self.assertEqual(pages, [1, 2])
        self.assertTrue(verified.history_complete)
        self.assertEqual(verified.evidence.status, "ok")
        pages.clear()

        def endless(req):
            pages.append(req.url.params["page"])
            return httpx.Response(200, json=[release(f"v3.0.{i}") for i in range(upstream._PAGE_SIZE)])

        (missing,) = await self.check(self.collector(endless), request())
        self.assertEqual(len(pages), upstream._MAX_PAGES)
        self.assertEqual(missing.evidence.reason, "release_history_incomplete")

    async def test_status_errors_and_no_redirects(self):
        for status in (403, 429, 404, 302, 500):
            with self.subTest(status=status):
                calls = []

                def handler(req, calls=calls, status=status):
                    calls.append(req)
                    return httpx.Response(status, headers={"Location": "https://localhost/secrets"})

                collector = self.collector(handler)
                (first,) = await self.check(collector, request())
                (cached,) = await self.check(collector, request())
                self.assertEqual(first.evidence.reason, f"http_{status}")
                self.assertEqual(first, cached)
                self.assertEqual(len(calls), 1)

    async def test_incompatible_release_or_wrong_revision_never_green(self):
        calls = []

        def handler(req):
            calls.append(req)
            return httpx.Response(200, json=[release("v2.1.0"), release("v2.2.0", html_url="https://github.com/Other/Product/releases/tag/v2.2.0")])

        collector = self.collector(handler)
        (bad,) = await self.check(collector, request(), revision="sha256:" + "b" * 64)
        self.assertEqual(bad.evidence.reason, "catalog_revision_mismatch")
        self.assertEqual(calls, [])
        (result,) = await self.check(collector, request())
        self.assertEqual(result.evidence.status, "error")

    async def test_exact_build_and_ambiguous_aliases(self):
        collector = self.collector(lambda _: httpx.Response(200, json=[release("v2.1.0"), release("v2.2.0+build1")]))
        (result,) = await self.check(collector, request())
        self.assertEqual(result.evidence.reason, "published_version_missing")
        collector = self.collector(lambda _: httpx.Response(200, json=[release("2.1.0"), release("v2.1.0"), release("2.2.0")]))
        (result,) = await self.check(collector, request())
        self.assertEqual(result.evidence.reason, "published_version_ambiguous")

    async def test_publisher_sources_and_no_credential_leak(self):
        requests = []

        def handler(req):
            requests.append(req)
            if req.url.host == "git.deuxfleurs.fr":
                links = ["https://git.deuxfleurs.fr/Deuxfleurs/garage/releases/tag/v2.1.0", "https://git.deuxfleurs.fr/Deuxfleurs/garage/releases/tag/v2.2.0"]
            else:
                links = ["https://www.postgresql.org/docs/17/release-17-6.html", "https://www.postgresql.org/docs/release/18.1/"]
            return httpx.Response(200, text="<rss><channel>" + "".join(f"<item><title>untrusted text</title><link>{link}</link></item>" for link in links) + "</channel></rss>")

        pg = request("17.6", "18.1", strategy="vendor", feed=upstream._POSTGRES)
        pg = replace(pg, component=replace(pg.component, policy=replace(pg.component.policy, major_required=True, target_relation="newer")))
        garage, postgres = await self.check(self.collector(handler, github_token="-".join(("fixture", "token"))), request(feed=upstream._GARAGE), pg)
        self.assertEqual(garage.evidence.status, "ok")
        self.assertEqual(postgres.evidence.status, "ok")
        self.assertFalse(postgres.history_complete)
        self.assertEqual(postgres.target_url, "https://www.postgresql.org/docs/release/18.1/")
        self.assertTrue(all("Authorization" not in req.headers for req in requests))

    async def test_untrusted_or_malformed_payload(self):
        for response, feed in (
            (httpx.Response(200, json={"message": "unexpected"}), FEED),
            (httpx.Response(200, content=b"x" * (upstream._MAX_BODY + 1)), FEED),
            (httpx.Response(200, text='<!DOCTYPE rss [<!ENTITY x SYSTEM "file:///etc/passwd">]><rss>&x;</rss>'), upstream._GARAGE),
        ):
            with self.subTest(feed=feed):
                (result,) = await self.check(self.collector(lambda _, response=response: response), request(feed=feed))
                self.assertEqual(result.evidence.status, "error")
                self.assertIsNone(result.target_url)

    async def test_budget_and_failed_refresh(self):
        calls = []

        def handler(req):
            calls.append(req)
            return httpx.Response(200 if len(calls) == 1 else 503, json=[release("v2.1.0"), release("v2.2.0")])

        collector = self.collector(handler)
        with patch.object(upstream, "_CACHE_TTL", 0):
            (good,) = await self.check(collector, request())
            self.assertEqual(good.evidence.status, "ok")
        (failed,) = await self.check(collector, request())
        self.assertEqual(failed.evidence.status, "error")
        self.assertEqual(failed.evidence.reason, "http_503")
        with patch.object(upstream, "_BATCH_REQUESTS", 0):
            (blocked,) = await self.check(self.collector(handler), request())
            self.assertEqual(blocked.evidence.reason, "batch_budget_exhausted")

    async def test_rate_limit_scoped_to_github_and_other_sources_not_called(self):
        calls = []

        def handler(req):
            calls.append(req)
            return httpx.Response(429)

        collector = self.collector(handler)
        first, blocked, unsupported = await self.check(
            collector,
            request(),
            request(feed="https://github.com/publisher/other/releases.atom"),
            request(feed="https://intranet.invalid/releases.rss"),
        )
        self.assertEqual(first.evidence.reason, "http_429")
        self.assertEqual(blocked.evidence.reason, "github_rate_budget_exhausted")
        self.assertEqual(unsupported.evidence.reason, "upstream_source_unsupported")
        self.assertEqual(len(calls), 1)

    async def test_vendor_and_calver_need_reviewed_policy(self):
        collector = self.collector(lambda _: httpx.Response(200, json=[release("2026.1"), release("2026.2")]))
        row = request("2026.1", "2026.2", strategy="calver")
        (invalid,) = await self.check(collector, row)
        self.assertEqual(invalid.evidence.reason, "version_or_policy_unverified")
        row = replace(row, component=replace(row.component, policy=replace(row.component.policy, major_required=False)))
        (verified,) = await self.check(collector, row)
        self.assertEqual(verified.evidence.status, "ok")


if __name__ == "__main__":
    unittest.main()
