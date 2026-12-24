"""Shared helpers for health and inverse-reachability probes."""

from __future__ import annotations

import asyncio
import ssl
import time
from functools import cache
from typing import Any

import httpx

from nabla.utils.logger import _redact_value


async def cancel_unfinished_tasks(*tasks: asyncio.Future[Any]) -> None:
    """Stop remaining probes and retrieve errors from every owned task."""
    pending = []
    for task in tasks:
        if not task.done():
            task.cancel()
            pending.append(task)
        elif not task.cancelled():
            task.exception()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)


@cache
def verified_ssl_context() -> ssl.SSLContext:
    """Build httpx's default trust context once per process.

    Loading the CA bundle per ``AsyncClient`` costs ~8 ms of synchronous CPU,
    which blocks the event loop once per probed target during fan-out.
    """
    return httpx.create_ssl_context()


@cache
def unverified_ssl_context() -> ssl.SSLContext:
    """Shared context for reachability-only probes that must ignore CA trust."""
    return httpx.create_ssl_context(verify=False)


def elapsed_ms(started: float) -> int:
    """Return non-negative whole milliseconds since a ``perf_counter`` mark."""
    return max(0, round((time.perf_counter() - started) * 1000))


def normalize_probe_error(message: str) -> str:
    """Collapse noisy upstream errors to short, user-facing diagnostics."""
    if "cloudflare tunnel error" in message.lower():
        return "Cloudflare Tunnel error"
    # Expurger avant de tronquer : une coupe ne doit pas laisser un secret partiel.
    # Les messages httpx citent l'URL sondée (identifiants, ?api_key=) et sortent dans les API santé.
    return str(_redact_value(message))[:500]


def normalize_probe_result_errors(result: dict[str, Any]) -> dict[str, Any]:
    """Normalize the optional ``error`` field of one probe result."""
    err = result.get("error")
    if isinstance(err, str):
        return {**result, "error": normalize_probe_error(err)}
    return result


def looks_like_tls_error(message: str) -> bool:
    """Return whether a sanitized transport error is TLS/certificate related."""
    lower = message.lower()
    return any(
        marker in lower
        for marker in (
            "certificate",
            "cert verify",
            "hostname mismatch",
            "ssl",
            "tls",
            "unable to verify",
        )
    )


def is_textual_response(response: httpx.Response) -> bool:
    """Return whether a bounded response body is safe/useful for application checks."""
    content_type = response.headers.get("content-type", "").lower()
    return content_type.startswith("text/") or any(marker in content_type for marker in ("application/json", "application/problem+json", "application/xml"))


async def probe_https_tls_trusted(url: str) -> bool | None:
    """Return whether the default CA store trusts an HTTPS endpoint."""
    target = url.strip()
    if not target.lower().startswith("https:"):
        return None
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(5.0),
            verify=verified_ssl_context(),
            follow_redirects=True,
        ) as client:
            await client.get(target, headers={"User-Agent": "nabla-tls-verify/1.0"})
    except ssl.SSLError:
        return False
    except httpx.HTTPError as exc:
        if isinstance(exc.__cause__, ssl.SSLError):
            return False
        return None
    except OSError:
        return None
    return True
