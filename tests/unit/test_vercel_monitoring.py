"""Public provider status and exact, project-scoped automation credentials."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from nabla.api import vercel_monitoring as vercel


class VercelMonitoringTests(unittest.IsolatedAsyncioTestCase):
    def test_exact_project_and_separate_credentials(self):
        alban = SimpleNamespace(
            service_id="site-alban",
            entity_ref="component:default/site-alban",
            external_hosted=True,
            access_required=False,
            public_https_probe_url="https://www.albanandrieu.com/",
        )
        self.assertEqual(vercel.vercel_project(alban), "site-alban")
        for target in ("https://www.albanandrieu.com.evil.example/", "https://www.albanandrieu.com:8443/", "https://www.albanandrieu.com/?token=x", "http://www.albanandrieu.com/"):
            alban.public_https_probe_url = target
            self.assertIsNone(vercel.vercel_project(alban))
        alban.public_https_probe_url = "https://www.bababou.com/"
        self.assertIsNone(vercel.vercel_project(alban))
        alban.service_id, alban.entity_ref = "site-bababou", "component:default/site-bababou"
        self.assertEqual(vercel.vercel_project(alban), "site-bababou")
        with patch.dict("os.environ", {"VERCEL_SITE_ALBAN_BYPASS_SECRET": "fake-alban-value", "CF_ACCESS_CLIENT_SECRET": "fake-cloudflare-value"}, clear=True):
            self.assertEqual(vercel.bypass_secret("site-alban"), "fake-alban-value")
            self.assertIsNone(vercel.bypass_secret("site-bababou"))
        with patch.dict("os.environ", {"VERCEL_SITE_ALBAN_BYPASS_SECRET": "VERCEL_SITE_ALBAN_BYPASS_SECRET"}, clear=True):
            self.assertIsNone(vercel.bypass_secret("site-alban"))

    async def test_status_is_cached_and_only_allowlisted_indicator_returned(self):
        requests = []

        def response(request):
            requests.append(request)
            return httpx.Response(200, json={"status": {"indicator": "major", "description": "untrusted upstream text"}})

        with patch.object(vercel, "_status_cache", None):
            async with httpx.AsyncClient(transport=httpx.MockTransport(response)) as client:
                one = await vercel.provider_status(client)
                two = await vercel.provider_status(client)
            self.assertEqual(one, two)
            self.assertEqual(one["indicator"], "major")
            self.assertEqual(set(one), {"indicator", "observed_at"})
            self.assertEqual(len(requests), 1)
            self.assertEqual(str(requests[0].url), vercel.STATUS_URL)
            self.assertNotIn("x-vercel-protection-bypass", requests[0].headers)

    def test_cached_provider_status_is_a_copy_and_expires(self):
        sample = {"indicator": "minor", "observed_at": "2027-01-02T00:00:00+00:00"}
        with patch.object(vercel, "_status_cache", (100.0, sample)), patch.object(vercel.time, "monotonic", return_value=101.0) as clock:
            retained = vercel.cached_provider_status()
            self.assertEqual(retained, sample)
            retained["indicator"] = "none"
            self.assertEqual(vercel.cached_provider_status()["indicator"], "minor")
            clock.return_value = 100.0 + vercel._STATUS_TTL
            self.assertIsNone(vercel.cached_provider_status())

    async def test_status_redirect_and_invalid_payload_never_claim_operational(self):
        for response in (
            httpx.Response(302, headers={"location": "https://invalid.example/"}),
            httpx.Response(200, json={"status": {"indicator": "unexpected"}}),
            httpx.Response(200, content=b"x" * 17000),
        ):
            requests = []

            def handle(request, requests=requests, response=response):
                requests.append(request)
                return response

            with patch.object(vercel, "_status_cache", None):
                async with httpx.AsyncClient(transport=httpx.MockTransport(handle), follow_redirects=True) as client:
                    result = await vercel.provider_status(client)
                self.assertEqual(result["indicator"], "unknown")
                self.assertEqual(len(requests), 1)
