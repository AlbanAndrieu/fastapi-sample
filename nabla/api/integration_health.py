"""Health probes for optional external integrations used by ``/healthz``."""

from __future__ import annotations

import asyncio
import socket
from typing import Any
from urllib.parse import urlsplit

import httpx

from nabla.api.health_probe_utils import (
    normalize_probe_error as _normalize_probe_error,
    probe_https_tls_trusted,
)
from nabla.api.sickz_cloudflare_edge import _probe_http_edge_evidence, cloudflare_edge_block, edge_blocked_probe_result
from nabla.config_settings import (
    DD_AGENT_HOST,
    DD_TRACE_AGENT_PORT,
    DD_TRACE_AGENT_URL,
    PYROSCOPE_ENABLED,
    PYROSCOPE_ENDPOINT,
    get_openid_config,
    keycloak_configured,
    get_settings,
)
from nabla.feature_flags import (
    get_unleash_settings,
    unleash_requests_kwargs as _unleash_requests_kwargs,
)
from nabla.integrations.appwrite_client import appwrite_health
from nabla.utils.sentry_config import select_sentry_health_dsn, sentry_destination, sentry_dsn_is_reachable


def probe_appwrite_health() -> dict[str, Any]:
    try:
        appwrite_health()
    except RuntimeError as exc:
        message = str(exc)
        if "must be configured" in message or "not installed" in message:
            return {
                "reachable": None,
                "skipped": True,
                "reason": message,
            }
        return {"reachable": False, "error": _normalize_probe_error(message)}
    except Exception as exc:
        return {"reachable": False, "error": _normalize_probe_error(str(exc))}
    return {"reachable": True}


def probe_keycloak_well_known() -> dict[str, Any]:
    if not keycloak_configured():
        return {
            "reachable": None,
            "skipped": True,
            "reason": "KEYCLOAK_SERVER_URL is not configured",
        }
    try:
        config = get_openid_config()
    except Exception as exc:
        body = getattr(exc, "response_body", None)
        text = body.decode("utf-8", "replace") if isinstance(body, bytes) else str(exc)
        status = getattr(exc, "response_code", None)
        # The edge blocked the observer before the origin: unknown, not an outage.
        edge_block = cloudflare_edge_block(status if isinstance(status, int) else 403, {}, text)
        if edge_block is not None:
            return edge_blocked_probe_result(edge_block, service="Keycloak OpenID discovery", http_status=status)
        return {"reachable": False, "error": _normalize_probe_error(str(exc))}
    if isinstance(config, dict) and config.get("issuer"):
        return {"reachable": True}
    if "cloudflare tunnel error" in str(config).lower():
        return {"reachable": False, "error": _normalize_probe_error(str(config))}
    return {
        "reachable": False,
        "error": _normalize_probe_error("unexpected OpenID well-known response"),
    }


def probe_unleash_client_features() -> dict[str, Any]:
    settings = get_unleash_settings()
    if not settings.configured:
        return {
            "reachable": None,
            "skipped": True,
            "reason": "UNLEASH_INSTANCE_ID is not configured",
        }
    url = f"{settings.api_url}/client/features"
    verify = _unleash_requests_kwargs(settings).get("verify", True)
    try:
        with httpx.Client(
            timeout=float(settings.unleash_request_timeout),
            verify=verify,
        ) as http_client:
            response = http_client.get(
                url,
                headers={
                    "UNLEASH-APPNAME": settings.unleash_app_name,
                    "UNLEASH-INSTANCEID": settings.instance_id,
                },
            )
    except Exception as exc:
        return {"reachable": False, "error": _normalize_probe_error(str(exc))}
    return {
        "reachable": response.status_code < 500,
        "http_status": response.status_code,
    }


def probe_sentry_reachable() -> dict[str, Any]:
    """Check the configured Sentry health target without masking local outages."""
    dsn, target = select_sentry_health_dsn()
    if not dsn:
        return {
            "reachable": None,
            "skipped": True,
            "reason": "SENTRY_LOCAL_DSN and SENTRY_DSN are not configured",
        }
    # Host/port only (no key, no project): lets the board show which edge or origin was probed.
    destination = {k: v for k, v in sentry_destination(dsn, target).items() if k in ("scheme", "host", "port")}
    if not sentry_dsn_is_reachable(dsn):
        return {"reachable": False, "target": target, "probe": "dsn_socket", "destination": destination}
    if target == "cloud":
        # Sentry SaaS is not behind our Cloudflare edge: its TLS handshake is real evidence.
        return {"reachable": True, "target": target, "probe": "dsn_socket", "destination": destination}
    # A handshake to a self-hosted DSN behind Cloudflare only proves the edge. Ask Sentry itself through the
    # shared edge probe: anonymous first, then the homelab Service Token when Access blocks (albandrieu.com only).
    parsed = urlsplit(dsn)
    netloc = (parsed.hostname or "") + (f":{parsed.port}" if parsed.port else "")
    evidence = asyncio.run(_probe_http_edge_evidence(f"{parsed.scheme}://{netloc}/_health/"))
    return {"target": target, "probe": "http_health", "destination": destination, **sentry_health_from_edge_evidence(evidence)}


def sentry_health_from_edge_evidence(evidence: dict[str, Any]) -> dict[str, Any]:
    """Map shared edge evidence for Sentry ``/_health/`` to reachable True/False, or None when Access hides the origin."""
    token_used = evidence.get("cloudflare_service_auth_attempted") is True
    status = evidence.get("authenticated_http_status") if token_used else evidence.get("anonymous_initial_http_status")
    result: dict[str, Any] = {
        "http_status": status,
        "probe_auth_mode": "cloudflare_service_token" if token_used else "anonymous",
        "cloudflare_edge": evidence.get("cloudflare_http_evidence") is True,
    }
    if evidence.get("origin_reached") is False:
        reason = "Service Token not configured" if not evidence.get("cloudflare_service_token_configured") else "Access still blocked"
        return {
            **result,
            "reachable": None,
            "status_confirmed": False,
            "severity": "warning",
            "effective_state": "warn",
            "warning": f"⚠️ Cloudflare Access blocked the Sentry probe ({reason}); origin health is unverified.",
        }
    if not isinstance(status, int):
        return {**result, "reachable": False, "error": "Sentry /_health/ request failed"}
    return {**result, "reachable": 200 <= status < 300}


def probe_datadog_trace_agent() -> dict[str, Any]:
    if not (DD_TRACE_AGENT_URL or "").strip():
        return {
            "reachable": None,
            "skipped": True,
            "reason": "DD_TRACE_AGENT_URL is not configured",
        }
    try:
        with socket.create_connection(
            (DD_AGENT_HOST, int(DD_TRACE_AGENT_PORT)),
            timeout=3.0,
        ) as sock:
            sock.close()
    except OSError as exc:
        return {"reachable": False, "error": _normalize_probe_error(str(exc))}
    return {
        "reachable": True,
        "host": DD_AGENT_HOST,
        "port": int(DD_TRACE_AGENT_PORT),
    }


def probe_litellm_public_proxy() -> dict[str, Any]:
    """GET LiteLLM liveness; fall back to readiness then generic health."""
    settings = get_settings()
    base = (settings.litellm_healthz_url or "").strip().rstrip("/")
    if not base:
        return {
            "reachable": None,
            "skipped": True,
            "reason": "LITELLM_HEALTHZ_URL empty (litellm probe disabled)",
        }
    last_error = ""
    for path in ("/health/liveliness", "/health/readiness", "/health"):
        url = f"{base}{path}"
        try:
            with httpx.Client(timeout=5.0, follow_redirects=True) as http_client:
                response = http_client.get(url)
        except httpx.HTTPError as exc:
            last_error = _normalize_probe_error(str(exc))
            continue
        except Exception as exc:
            return {"reachable": False, "error": _normalize_probe_error(str(exc))}
        if response.is_success:
            return {
                "reachable": True,
                "http_status": response.status_code,
                "path": path,
                "url": url,
            }
        edge_block = cloudflare_edge_block(response.status_code, response.headers, response.text)
        if edge_block is not None:
            # Every fallback path crosses the same edge: stop instead of repeating the block.
            return {**edge_blocked_probe_result(edge_block, service="LiteLLM", http_status=response.status_code), "base": base, "path": path}
        last_error = f"http_status={response.status_code}"
    return {
        "reachable": False,
        "error": _normalize_probe_error(last_error or "no response"),
        "base": base,
    }


def probe_pyroscope_server() -> dict[str, Any]:
    """Probe Pyroscope readiness, keep the UI root as link, and check metrics separately."""
    if not PYROSCOPE_ENABLED:
        return {
            "reachable": None,
            "skipped": True,
            "reason": "Pyroscope profiling disabled",
        }
    base = (PYROSCOPE_ENDPOINT or "").strip().rstrip("/")
    if not base:
        return {
            "reachable": None,
            "skipped": True,
            "reason": "PYROSCOPE_ENDPOINT not configured",
        }

    ui_url = f"{base}/"
    ready_url = f"{base}/ready"
    metrics_url = f"{base}/metrics"
    # The UI root answers 200 even when the metastore never became ready.
    try:
        with httpx.Client(timeout=3.0, follow_redirects=True) as http_client:
            response = http_client.get(ready_url)
    except Exception as exc:
        return {
            "reachable": False,
            "error": _normalize_probe_error(str(exc)),
            "url": ui_url,
            "readiness_url": ready_url,
            "path": "/ready",
            "metrics_url": metrics_url,
            "metric_source": "prometheus",
        }

    result: dict[str, Any] = {
        "reachable": response.is_success,
        "http_status": response.status_code,
        "path": "/ready",
        "url": ui_url,
        "readiness_url": ready_url,
        "metrics_url": metrics_url,
        "metric_source": "prometheus",
    }
    if not response.is_success:
        result["error"] = _normalize_probe_error(
            f"Pyroscope /ready returned http_status={response.status_code}: {response.text.strip()[:200]}",
        )
        return result

    try:
        with httpx.Client(timeout=3.0, follow_redirects=True) as http_client:
            metrics_response = http_client.get(metrics_url)
    except httpx.HTTPError as exc:
        result["metrics_available"] = False
        result["metrics_error"] = _normalize_probe_error(str(exc))
        return result
    except Exception as exc:
        result["metrics_available"] = False
        result["metrics_error"] = _normalize_probe_error(str(exc))
        return result

    result["metrics_http_status"] = metrics_response.status_code
    result["metrics_available"] = metrics_response.is_success and bool(
        metrics_response.text.strip(),
    )
    if not result["metrics_available"]:
        result["metrics_error"] = _normalize_probe_error(
            f"Pyroscope metrics returned http_status={metrics_response.status_code}",
        )
    return result


async def enrich_integration_metadata(checks: dict[str, Any]) -> None:
    """Attach display URLs and trusted-TLS metadata to integration results."""
    # Each enricher owns a distinct key, so TLS probes can overlap safely.
    await asyncio.gather(_enrich_litellm(checks), _enrich_pyroscope(checks))


async def _enrich_litellm(checks: dict[str, Any]) -> None:
    result = checks.get("litellm")
    if not isinstance(result, dict) or result.get("skipped"):
        return
    settings = get_settings()
    base = (settings.litellm_healthz_url or "").strip().rstrip("/")
    probe_url = str(result.get("url") or "").strip()
    if not probe_url and base:
        probe_url = f"{base}/health"
    href = ""
    if probe_url.lower().startswith(("http://", "https://")):
        href = probe_url
    elif base:
        href = base if "://" in base else f"https://{base}"
        if not href.endswith("/"):
            href += "/"
    output: dict[str, Any] = {**result, "display_label": "LiteLLM"}
    if href:
        output["href"] = href
        output["tls_trusted"] = await probe_https_tls_trusted(href) if href.lower().startswith("https:") else None
    checks["litellm"] = output


async def _enrich_pyroscope(checks: dict[str, Any]) -> None:
    result = checks.get("pyroscope")
    if not isinstance(result, dict) or result.get("skipped") or not str(result.get("url") or "").strip():
        return
    url = str(result["url"]).strip()
    checks["pyroscope"] = {
        **result,
        "display_label": "Pyroscope",
        "href": url,
        "tls_trusted": (await probe_https_tls_trusted(url) if url.lower().startswith("https:") else None),
    }
