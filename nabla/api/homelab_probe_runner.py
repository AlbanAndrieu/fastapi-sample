"""Low-level bounded HTTP/TCP probe execution for homelab health."""

from __future__ import annotations

import asyncio
import ipaddress
from collections.abc import Awaitable, Callable
import re
import time
from typing import Any, Literal

import anyio
import httpx

from nabla.api.dns_probe import probe_dns_hostname
from nabla.api.health_probe_utils import elapsed_ms, is_textual_response, looks_like_tls_error
from nabla.api.catalog_routes import CatalogRoute
from nabla.api.homelab_probe_phase_tracker import mark_probe_phase
from nabla.api.homelab_probe_policy import SERVICE_FANOUT_BUDGET_SEC
from nabla.api.platform_health_diagnostics import short_error
from nabla.api.vercel_monitoring import bypass_secret, cached_provider_status, provider_status, vercel_project

HealthState = Literal["ok", "warn", "fail"]
HttpProbe = Callable[..., Awaitable[dict[str, Any]]]
EdgeProbe = Callable[[str], Awaitable[dict[str, Any]]]


_WARNING_HTTP_STATUSES = frozenset({401, 403, 407, 429})
_ACCESS_EDGE_HTTP_STATUSES = _WARNING_HTTP_STATUSES | frozenset(
    {301, 302, 303, 307, 308},
)
_MAX_APPLICATION_BODY_BYTES = 16_384
# Finish optional enrichment before the existing fan-out deadline, leaving
# enough time to return the already observed public HTTP result.
_VERCEL_ENRICHMENT_BUDGET_SEC = SERVICE_FANOUT_BUDGET_SEC - 0.2
_APPLICATION_ERROR_PREFIXES = (
    "error:",
    "fatal:",
    "exception:",
    "application error",
    "internal server error",
    "bad gateway",
    "service unavailable",
)
_APPLICATION_ERROR_MARKERS = (
    "traceback (most recent call last)",
    "uncaught exception",
    "unhandled exception",
)


def classify_public_http_status(status: int) -> HealthState:
    """Map an endpoint HTTP status to the public site health state."""
    if 200 <= status <= 399:
        return "ok"
    if status in _WARNING_HTTP_STATUSES:
        return "warn"
    return "fail"


def _application_error_from_response(response: httpx.Response) -> str | None:
    """Detect explicit application failures hidden behind a successful HTTP status."""
    if not (200 <= response.status_code <= 299) or not is_textual_response(response):
        return None

    content_type = response.headers.get("content-type", "").lower()
    if "json" in content_type:
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if isinstance(payload, dict):
            value = payload.get("error") or payload.get("errors") or payload.get("exception")
            if value:
                message = re.sub(r"\s+", " ", str(value)).strip()
                return message[:240] or "Application error"

    text = response.text[:_MAX_APPLICATION_BODY_BYTES].strip()
    if not text:
        return None

    lowered_raw = text.casefold()
    plain = re.sub(r"<[^>]+>", " ", text)
    plain = re.sub(r"\s+", " ", plain).strip()
    lowered_plain = plain.casefold()
    if any(lowered_plain.startswith(prefix) for prefix in _APPLICATION_ERROR_PREFIXES):
        return plain[:240]
    if any(marker in lowered_raw for marker in _APPLICATION_ERROR_MARKERS):
        return plain[:240]
    if re.search(
        r"<(?:title|h1)[^>]*>\s*(?:error|fatal|exception|application error|"
        r"internal server error|bad gateway|service unavailable)\b",
        text,
        flags=re.IGNORECASE,
    ):
        return plain[:240]
    return None


def _unsafe_public_dns_answers(evidence: dict[str, Any]) -> bool:
    """Reject non-global DNS answers before issuing a public HTTP request."""
    if evidence.get("dns_state") != "ok":
        return False
    addresses = evidence.get("dns_resolved")
    if not isinstance(addresses, list) or not addresses:
        return True
    for address in addresses:
        try:
            if not isinstance(address, str) or not ipaddress.ip_address(address).is_global:
                return True
        except ValueError:
            return True
    return False


async def probe_http_endpoint(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    *,
    service_id: str,
    name: str,
    url: str,
    automation_secret: str | None = None,
) -> dict[str, Any]:
    """Probe HTTP and measure scheduling separately from DNS and HTTP I/O."""
    started = time.perf_counter()
    dns_evidence: dict[str, Any] = {}
    queue_wait_ms: int | None = None
    dns_probe_ms: int | None = None
    http_request_ms: int | None = None
    request_count = 0
    headers = {"User-Agent": "nabla-homelab-health/1.0"}
    if automation_secret is not None:
        headers["x-vercel-protection-bypass"] = automation_secret
    # Preserve the client's anonymous redirect policy; authenticated requests
    # must never follow a redirect, for either HEAD or the GET fallback.
    follow_redirects = automation_secret is None and client.follow_redirects
    mark_probe_phase("waiting_on_semaphore")
    try:
        async with semaphore:
            queue_wait_ms = elapsed_ms(started)
            hostname = httpx.URL(url).host
            mark_probe_phase("dns_in_progress")
            dns_started = time.perf_counter()
            try:
                if hostname:
                    dns_evidence = await probe_dns_hostname(hostname)
            finally:
                dns_probe_ms = elapsed_ms(dns_started)
            if _unsafe_public_dns_answers(dns_evidence) or (automation_secret is not None and dns_evidence.get("dns_state") != "ok"):
                # Never issue HTTP to a hostname resolving to LAN/non-global IPs.
                return {
                    "id": service_id,
                    "name": name,
                    "url": url,
                    "reachable": None,
                    "http_status": 0,
                    "state": "warn",
                    "tls_trusted": None,
                    "probe_blocked": True,
                    "error_kind": "non_global_dns_answer",
                    "warning": "Public probe blocked by DNS address policy",
                    **dns_evidence,
                    "probe_timing": {
                        "queue_wait_ms": queue_wait_ms,
                        "dns_probe_ms": dns_probe_ms,
                        "http_request_ms": None,
                        "http_request_count": 0,
                    },
                    "latency_ms": elapsed_ms(started),
                }
            mark_probe_phase("head_get_in_progress")
            http_started = time.perf_counter()
            try:
                request_count += 1
                response = await client.head(
                    url,
                    headers=headers,
                    follow_redirects=follow_redirects,
                )
                should_get = response.status_code in {405, 501} or (200 <= response.status_code <= 299 and is_textual_response(response))
                if should_get:
                    request_count += 1
                    response = await client.get(
                        url,
                        headers={
                            **headers,
                            "Range": f"bytes=0-{_MAX_APPLICATION_BODY_BYTES - 1}",
                            "Accept": "text/html,text/plain,application/json,*/*;q=0.1",
                        },
                        follow_redirects=follow_redirects,
                    )
            finally:
                http_request_ms = elapsed_ms(http_started)
        status = response.status_code
        application_error = _application_error_from_response(response)
        result: dict[str, Any] = {
            "id": service_id,
            "name": name,
            "url": url,
            "reachable": True,
            "http_status": status,
            "state": ("fail" if application_error else classify_public_http_status(status)),
            "tls_trusted": True,
        }
        if application_error:
            result["application_error"] = "Application error" if automation_secret is not None else application_error
    except (httpx.HTTPError, OSError) as exc:
        error = type(exc).__name__ if automation_secret is not None else short_error(exc)
        result = {
            "id": service_id,
            "name": name,
            "url": url,
            "reachable": False,
            "http_status": 0,
            "state": "fail",
            "tls_trusted": False if looks_like_tls_error(error) else None,
            "error": error,
        }
    result.update(dns_evidence)
    # Missing phase timing means the phase did not finish (or never started),
    # not zero latency. Never expose DNS answers, headers or body in timings.
    result["probe_timing"] = {
        "queue_wait_ms": queue_wait_ms,
        "dns_probe_ms": dns_probe_ms,
        "http_request_ms": http_request_ms,
        "http_request_count": request_count,
    }
    result["latency_ms"] = elapsed_ms(started)
    return result


async def _vercel_bypass_evidence(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    service: CatalogRoute,
    result: dict[str, Any],
    project: str,
    http_probe: HttpProbe,
) -> None:
    secret = bypass_secret(project)
    url = service.public_https_probe_url
    if secret is None or url is None or result.get("probe_blocked") is True or result.get("dns_state") != "ok":
        if secret is not None:
            result["vercel_bypass_state"] = "not_run"
        return
    # A timeout must not be reported as a missing credential or as success.
    result.update(
        vercel_bypass_state="unverified",
        public_probe_auth_mode="vercel_automation_bypass",
        public_probe_verification="authenticated_origin_unverified",
        origin_reached=False,
    )
    mark_probe_phase("access_secondary_in_progress")
    started = time.perf_counter()
    try:
        # Same guarded DNS/HTTP path and concurrency budget; credentials never follow
        # redirects. Do not copy errors, bodies, headers or URLs from this request.
        secondary = await http_probe(client, semaphore, service_id=service.service_id, name=service.name, url=url, automation_secret=secret)
        authenticated = int(secondary.get("http_status") or 0)
        passed = 200 <= authenticated < 300 and secondary.get("state") == "ok" and secondary.get("tls_trusted") is True
        result.update(
            authenticated_http_status=authenticated,
            vercel_bypass_state="pass" if passed else "fail" if authenticated >= 400 else "unverified",
            public_probe_verification="authenticated_origin_observed" if passed else "authenticated_origin_unverified",
            origin_reached=passed,
        )
    finally:
        timing = result.get("probe_timing")
        if isinstance(timing, dict):
            timing["access_secondary_ms"] = elapsed_ms(started)


async def _store_provider_status(client: httpx.AsyncClient, result: dict[str, Any]) -> None:
    result["provider_status"] = await provider_status(client)


async def _vercel_evidence(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    service: CatalogRoute,
    result: dict[str, Any],
    project: str,
    http_probe: HttpProbe,
    *,
    deadline: float,
) -> None:
    """Keep the original public evidence even if optional enrichment times out."""
    status = int(result.get("http_status") or 0)
    result["external_provider"] = "vercel"
    result["provider_status"] = cached_provider_status() or {"indicator": "unknown", "observed_at": None}
    needs_bypass = status in {401, 403, 429}
    if needs_bypass:
        result.update(
            state="fail",
            anonymous_http_status=status,
            anonymous_initial_http_status=status,
            error_kind="rate_limited" if status == 429 else "edge_access_denied",
            vercel_bypass_state="not_run",
        )
    # Do not let provider I/O or the secondary machine probe erase a valid
    # anonymous response. Both share the deadline of the original fan-out.
    if asyncio.get_running_loop().time() >= deadline:
        return
    try:
        async with asyncio.timeout_at(deadline), asyncio.TaskGroup() as enrichment:
            enrichment.create_task(_store_provider_status(client, result))
            if needs_bypass:
                result["vercel_bypass_state"] = "not_configured"
                await _vercel_bypass_evidence(client, semaphore, service, result, project, http_probe)
    except TimeoutError:
        # TaskGroup drains unfinished work; the primary result and any completed
        # independent evidence are still available to the board and signed relay.
        return


async def probe_public_service(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    service: CatalogRoute,
    *,
    http_probe: HttpProbe,
    edge_probe: EdgeProbe,
) -> dict[str, Any]:
    """Probe one approved public service, including Cloudflare Access evidence."""
    url = service.public_https_probe_url
    if url is None:
        raise ValueError("service is not approved for public HTTPS probing")
    enrichment_deadline = asyncio.get_running_loop().time() + _VERCEL_ENRICHMENT_BUDGET_SEC
    result = await http_probe(
        client,
        semaphore,
        service_id=service.service_id,
        name=service.name,
        url=url,
    )
    initial_status = int(result.get("http_status") or 0)
    project = vercel_project(service)
    if project is not None:
        await _vercel_evidence(client, semaphore, service, result, project, http_probe, deadline=enrichment_deadline)
        return result
    needs_edge_probe = service.access_required and initial_status in _ACCESS_EDGE_HTTP_STATUSES
    result["cloudflare_access_secondary_probe_eligible"] = needs_edge_probe
    result["cloudflare_access_secondary_probe_attempted"] = False
    if not needs_edge_probe:
        return result

    result["cloudflare_access_secondary_probe_attempted"] = True
    mark_probe_phase("access_secondary_in_progress")
    edge_started = time.perf_counter()
    edge_evidence = await edge_probe(url)
    # This call is deliberately outside the HTTP semaphore. Account for that
    # extra latency independently rather than assuming TCP/DNS is slow.
    timing = result.get("probe_timing")
    if isinstance(timing, dict):
        timing["access_secondary_ms"] = elapsed_ms(edge_started)
    result.update(edge_evidence)
    result["anonymous_http_status"] = int(
        edge_evidence.get("anonymous_initial_http_status") or initial_status,
    )
    if edge_evidence.get("cloudflare_service_token_access_passed") is not True:
        default_deny = edge_evidence.get("cloudflare_default_deny") is True
        access_signal = edge_evidence.get("cloudflare_access_signal") is True
        result["state"] = "warn"
        result["origin_reached"] = False
        result["cloudflare_service_token_rejected"] = edge_evidence.get("cloudflare_service_auth_attempted") is True and edge_evidence.get(
            "cloudflare_service_token_http_status",
        ) in {401, 403}
        result["public_probe_auth_mode"] = "cloudflare_access_blocked" if access_signal or default_deny else "cloudflare_access_unconfirmed"
        result["public_probe_verification"] = "access_protected_origin_unverified" if access_signal or default_deny else "origin_unverified"
        return result

    authenticated_status = int(
        edge_evidence.get("authenticated_http_status") or edge_evidence.get("cloudflare_service_token_http_status") or 0,
    )
    result["http_status"] = authenticated_status
    result["state"] = classify_public_http_status(authenticated_status) if authenticated_status > 0 else "warn"
    # A successful Access handshake alone is not proof of a healthy origin.
    if authenticated_status >= 200 and authenticated_status < 400 and edge_evidence.get("origin_reached") is not True:
        result["state"] = "warn"
    result["reachable"] = authenticated_status > 0
    result["origin_reached"] = edge_evidence.get("origin_reached") is True
    result["public_probe_auth_mode"] = "cloudflare_service_token"
    result["public_probe_verification"] = "authenticated_origin_observed" if result["origin_reached"] else "authenticated_origin_unverified"
    return result


async def _probe_declared_internal_api(url: str, *, timeout_seconds: float, transport: httpx.AsyncBaseTransport | None = None) -> dict[str, Any]:
    """One bounded read-only GET, no redirects, credentials or body retention."""
    result: dict[str, Any] = {"api_probe_url": url, "api_probe_state": "unknown"}
    try:
        async with (
            asyncio.timeout(timeout_seconds),
            httpx.AsyncClient(
                timeout=timeout_seconds,
                follow_redirects=False,
                trust_env=False,
                transport=transport,
            ) as client,
            client.stream("GET", url, headers={"Accept": "application/json"}) as response,
        ):
            status = response.status_code
            result["api_http_status"] = status
            # A login HTML page with status 200 is not functional API evidence.
            content_type = response.headers.get("content-type", "").lower()
            json_response = "application/json" in content_type or "+json" in content_type
            result["api_probe_state"] = "ok" if 200 <= status < 300 and json_response else "expected" if status in {401, 403} else "fail" if status >= 500 else "unknown"
    except (TimeoutError, httpx.HTTPError, OSError):
        # A TCP pass is still valid; no invented API verdict on budget expiry.
        result["api_probe_state"] = "unknown"
    return result


async def probe_internal_service(
    semaphore: asyncio.Semaphore,
    service: CatalogRoute,
    *,
    timeout_seconds: float,
) -> dict[str, Any]:
    """Probe one internal TCP target under the supplied timeout budget."""
    host = service.backend_host
    port = service.backend_port
    if not host or port is None:
        raise ValueError("service has no internal host/port target")

    started = time.perf_counter()
    mark_probe_phase("waiting_on_semaphore")
    try:
        async with semaphore:
            mark_probe_phase("tcp_in_progress")
            with anyio.fail_after(timeout_seconds):
                stream = await anyio.connect_tcp(host, port)
                await stream.aclose()
        result: dict[str, Any] = {
            "id": service.service_id,
            "name": service.name,
            "host": host,
            "port": port,
            "reachable": True,
            "state": "ok",
        }
    except (OSError, TimeoutError) as exc:
        result = {
            "id": service.service_id,
            "name": service.name,
            "host": host,
            "port": port,
            "reachable": False,
            "state": "fail",
            "error": short_error(exc),
        }
    if result["reachable"] and (api_url := service.internal_api_probe_url):
        remaining = timeout_seconds - (time.perf_counter() - started)
        if remaining > 0:
            try:
                async with asyncio.timeout(remaining), semaphore:
                    result.update(await _probe_declared_internal_api(api_url, timeout_seconds=remaining))
            except TimeoutError:
                result.update(api_probe_url=api_url, api_probe_state="unknown")
    result["latency_ms"] = elapsed_ms(started)
    return result
