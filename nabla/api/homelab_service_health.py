"""Pure service-level reconciliation for homelab health evidence."""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from nabla.api.cloudflare_tunnels import representative_tunnel_ingress
from nabla.api.cloudflare_tunnels import CloudflareTunnelObservation
from nabla.api.homelab_declared import RuntimeBinding
from nabla.api.homelab_probe_evidence import PROBE_EVIDENCE_TTL_SEC
from nabla.api.catalog_routes import CatalogRoute
from nabla.api.homelab_runtime import ObservedApp, TrueNASRuntimeSnapshot, match_runtime_binding

HealthState = str
_RUNNING_APP_STATES = frozenset({"ACTIVE", "HEALTHY", "RUNNING", "STARTED", "UP"})
_DOWN_APP_STATES = frozenset({"CRASHED", "DEPLOYING", "DOWN", "ERROR", "FAILED", "STOPPED", "STOPPING"})
_HEALTHY_TUNNEL_STATES = frozenset({"ACTIVE", "HEALTHY", "OK", "UP"})
_DOWN_TUNNEL_STATES = frozenset({"DOWN", "FAILED", "INACTIVE"})
_KEY_RE = re.compile(r"[^a-z0-9]+")
# Cloudflare Access probe evidence: distinguishes a protected anonymous 403/302,
# a rejected service token and a really observed origin. Never secrets or URLs.
_ACCESS_EVIDENCE_KEYS = (
    "cloudflare_access_secondary_probe_eligible",
    "cloudflare_access_secondary_probe_attempted",
    "public_probe_verification",
    "public_probe_auth_mode",
    "anonymous_http_status",
    "origin_reached",
    "cloudflare_service_token_rejected",
    "external_provider",
    "provider_status",
    "authenticated_http_status",
    "vercel_bypass_state",
    "error_kind",
)
_NIGHT_WINDOW_ZONE = ZoneInfo("Europe/Paris")


def in_night_window(now: datetime) -> bool:
    """Mirror nabla-compose reconcile-night-window-cron.py: 01:00-07:00 TrueNAS time, Monday to Saturday."""
    local = now.astimezone(_NIGHT_WINDOW_ZONE)
    return local.weekday() < 6 and 1 <= local.hour < 7


def mark_scheduled_off_window(
    rows: list[dict[str, Any]],
    services: Iterable[CatalogRoute],
    now: datetime,
) -> list[dict[str, Any]]:
    """Show a night-only service that is not up outside its window as scheduled, never as an outage."""
    night = {service.service_id for service in services if service.schedule == "night"}
    off_window = not in_night_window(now)
    for row in rows:
        if row.get("id") not in night:
            continue
        row["schedule"] = "night"
        if off_window and (row.get("effective_state") or row.get("state")) != "ok":
            row.update({key: "scheduled" for key in ("state", "local_state", "effective_state") if key in row})
    return rows


NOT_DEPLOYED_LIFECYCLES = frozenset({"planned", "disabled"})


def mark_not_deployed(rows: list[dict[str, Any]], services: Iterable[CatalogRoute]) -> list[dict[str, Any]]:
    """F14 (16/11): a planned or disabled App that does not answer is not deployed, never an outage."""
    lifecycle = {service.service_id: service.lifecycle for service in services if service.lifecycle in NOT_DEPLOYED_LIFECYCLES}
    for row in rows:
        state = lifecycle.get(str(row.get("id")))
        if state is None:
            continue
        row["lifecycle"] = state
        if (row.get("effective_state") or row.get("state")) != "ok":
            row["not_deployed"] = True
            row.update({key: "unknown" for key in ("state", "local_state", "effective_state") if key in row})
    return rows


def _key(value: str | None) -> str:
    return _KEY_RE.sub("-", (value or "").strip().lower()).strip("-")


def _hostname(url: str | None) -> str | None:
    if not url:
        return None
    try:
        return (urlsplit(url).hostname or "").lower().rstrip(".") or None
    except ValueError:
        return None


def _normalized_url(url: str | None) -> str | None:
    if not url:
        return None
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None
    return url.rstrip("/") + "/"


def _observation_age_seconds(observed_at: str | None) -> int | None:
    if not observed_at:
        return None
    try:
        observed = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - observed.astimezone(timezone.utc)).total_seconds()
    return max(0, int(age))


def _probe_clock(*results: dict[str, Any] | None) -> dict[str, float]:
    """Oldest age and tightest limit of the probe evidence a row relies on.

    site_health_v2 keeps a row of a stale board snapshot only while this clock
    is valid; without it every row turned UNKNOWN each time the 30 s board
    cache expired, so the public counts flapped between refreshes.
    """
    clocks = [
        (float(result["probe_age_seconds"]), float(result["probe_stale_after_seconds"]))
        for result in results
        if result
        and all(
            isinstance(result.get(key), (int, float)) and not isinstance(result.get(key), bool) and math.isfinite(result[key])
            for key in ("probe_age_seconds", "probe_stale_after_seconds")
        )
    ]
    if not clocks:
        return {}
    return {
        "probe_age_seconds": max(age for age, _ in clocks),
        "probe_stale_after_seconds": min(limit for _, limit in clocks),
    }


def observation_clock(observed_at: str | None, *, stale: bool) -> dict[str, float]:
    """Clock for runtime/tunnel-only evidence, kept as long as probe evidence."""
    age = _observation_age_seconds(observed_at)
    if stale or age is None:
        return {}
    return {"probe_age_seconds": float(age), "probe_stale_after_seconds": PROBE_EVIDENCE_TTL_SEC}


def _runtime_app_for_service(
    service: CatalogRoute,
    runtime: TrueNASRuntimeSnapshot | None,
    binding: RuntimeBinding | None,
) -> ObservedApp | None:
    if service.external_hosted or runtime is None or not runtime.reachable:
        return None
    if binding is not None and binding.provider == "truenas-app":
        matches = [app for app in runtime.apps if match_runtime_binding(app, binding)[0]]
        if len(matches) == 1:
            return matches[0]
        if matches:
            return None
        # The appId is stable across the Open WebUI Compose service rename.
        # Recognize the unique app, but surface its legacy container as drift.
        if service.service_id == "openwebui" and binding.app_id == "openwebui":
            app_matches = [app for app in runtime.apps if app.app_id == binding.app_id]
            return app_matches[0] if len(app_matches) == 1 else None
        return None
    if binding is not None:
        # A Kubernetes workload or VM must never inherit an old TrueNAS App state.
        return None
    # Join on catalog identity (entity name, route id), never on display names.
    candidates = {_key(service.service_id), _key(service.entity_ref.split("/", 1)[1])}
    matches = [app for app in runtime.apps if candidates.intersection({_key(app.app_id), _key(app.name)})]
    return matches[0] if len(matches) == 1 else None


def _runtime_state(app: ObservedApp | None) -> HealthState | None:
    if app is None:
        return None
    state = app.state.strip().upper()
    if state in _RUNNING_APP_STATES:
        return "ok"
    if state in _DOWN_APP_STATES:
        return "fail"
    return "warn"


def _primary_container_state(
    app: ObservedApp | None,
    service: CatalogRoute,
    binding: RuntimeBinding | None,
) -> str | None:
    """Match a primary workload by explicit binding or exact application identity.

    Ignore init/migration sidecars that can exit normally. Do not infer a
    healthy container from the application-level TrueNAS RUNNING state.
    """
    if app is None:
        return None
    candidates = {
        _key(value)
        for value in (
            binding.container_service if binding else None,
            service.service_id,
            app.app_id,
        )
        if value
    }
    matches = [container for container in app.containers if _key(container.service_name) in candidates]
    if len(matches) != 1 or not matches[0].state:
        return None
    return matches[0].state.strip().upper() or None


def _runtime_binding_missing(
    binding: RuntimeBinding | None,
    runtime: TrueNASRuntimeSnapshot | None,
    app: ObservedApp | None,
) -> bool:
    """Return whether a declared TrueNAS app binding is absent from fresh runtime evidence."""
    if not (binding is not None and binding.provider == "truenas-app" and runtime is not None and runtime.reachable and not runtime.stale and app is None):
        return False
    # F14 (16/11): an ambiguous binding (two apps match) is unknown, not missing, so it never degrades dependents.
    return not any(match_runtime_binding(candidate, binding)[0] for candidate in runtime.apps)


def _tunnel_state(status: str | None) -> HealthState | None:
    normalized = (status or "").strip().upper()
    if normalized in _HEALTHY_TUNNEL_STATES:
        return "ok"
    if normalized in _DOWN_TUNNEL_STATES:
        return "fail"
    return "warn" if normalized else None


def _tunnel_by_hostname(
    observations: Iterable[CloudflareTunnelObservation],
) -> dict[str, dict[str, str | None]]:
    result: dict[str, dict[str, str | None]] = {}
    for hostname, (tunnel, ingress) in representative_tunnel_ingress(observations).items():
        result[hostname] = {
            "tunnel_status": ingress.status or tunnel.status,
            "tunnel_name": ingress.tunnel_name or tunnel.name,
        }
    return result


def _from_direct(
    direct: HealthState | None,
    internal: HealthState | None,
    runtime: HealthState | None,
    tunnel: HealthState | None,
) -> HealthState | None:
    if direct == "ok":
        if tunnel == "fail":
            return "warn"
        return "warn" if internal == "fail" else "ok"
    if direct == "warn":
        if tunnel == "fail":
            return "warn" if "ok" in {internal, runtime} else "fail"
        return "warn"
    if direct == "fail":
        return "warn" if "ok" in {internal, runtime} else "fail"
    return None


def _origin_verdict(
    *,
    origin_proven_up: bool,
    runtime: HealthState | None,
    runtime_missing: bool,
    origin_error: bool,
    application_error: bool,
) -> HealthState | None:
    """Runtime and origin evidence that decides before direct/edge precedence."""
    if runtime_missing:
        return "warn" if origin_proven_up else "fail"
    if origin_error:
        # F14 (16/11): a 5xx the origin itself returned after Access let the probe in is an outage,
        # not edge uncertainty that an open LAN port or a RUNNING app may soften.
        return "fail"
    if application_error:
        return "warn"
    if runtime == "fail":
        return "warn" if origin_proven_up else "fail"
    return None


def reconcile_service_state(
    *,
    direct: HealthState | None,
    internal: HealthState | None,
    runtime: HealthState | None,
    tunnel: HealthState | None,
    external: bool,
    direct_http_status: int = 0,
    application_error: bool = False,
    runtime_missing: bool = False,
    origin_error: bool = False,
) -> HealthState:
    """Apply evidence precedence without letting edge uncertainty invent downtime."""
    origin_proven_up = internal == "ok" or 200 <= direct_http_status < 300
    early = _origin_verdict(
        origin_proven_up=origin_proven_up,
        runtime=runtime,
        runtime_missing=runtime_missing,
        origin_error=origin_error,
        application_error=application_error,
    )
    if early is not None:
        return early

    direct_state = _from_direct(direct, internal, runtime, tunnel)
    if direct_state is not None:
        return direct_state
    if internal == "ok":
        return "ok"
    if internal == "fail":
        return "warn" if runtime == "ok" else "fail"
    if runtime == "ok":
        return "warn" if external else "ok"
    if tunnel is not None:
        return "warn"
    if any(state is not None for state in (internal, runtime, tunnel)):
        return "warn"
    return "unknown"


def _freshness(
    *,
    checked_at: str | None,
    direct_result: dict[str, Any] | None,
    internal_result: dict[str, Any] | None,
    runtime: TrueNASRuntimeSnapshot | None,
    app: ObservedApp | None,
    tunnel_evidence: dict[str, str | None] | None,
) -> tuple[str | None, int | None, bool]:
    if direct_result is not None or internal_result is not None or tunnel_evidence is not None:
        return checked_at, _observation_age_seconds(checked_at), False
    if runtime is not None and app is not None:
        return runtime.observed_at, _observation_age_seconds(runtime.observed_at), runtime.stale
    return None, None, False


def _enrich_service_row(
    row: dict[str, Any],
    *,
    service: CatalogRoute,
    runtime: TrueNASRuntimeSnapshot | None,
    cloudflare_stale: bool,
    cloudflare_status_confirmed: bool | None,
    cloudflare_warning: str | None,
    tunnel_evidence: dict[str, str | None] | None,
    direct_result: dict[str, Any] | None,
) -> None:
    """Attach optional notes/provider fields without inflating reconciliation complexity."""
    if runtime is not None:
        row["runtime_stale"] = runtime.stale
    if service.public and not service.external_hosted and cloudflare_status_confirmed is False:
        row["cloudflare_status_confirmed"] = False
        row["cloudflare_warning"] = cloudflare_warning or "⚠️ Cloudflare global status could not be confirmed"
    if tunnel_evidence is not None:
        row["tunnel_stale"] = cloudflare_stale
        row.update(tunnel_evidence)
    if direct_result is not None:
        for key in ("latency_ms", "error", "application_error", *_ACCESS_EVIDENCE_KEYS):
            if key in direct_result:
                row[key] = direct_result[key]


def _lan_probe_execution(
    service: CatalogRoute,
    result: dict[str, Any] | None,
    *,
    enabled: bool | None,
) -> str:
    """Record whether an actual LAN probe ran, separately from app health."""
    if not service.backend_host or service.backend_port is None:
        return "not-configured"
    if enabled is False:
        return "disabled"
    if not result or not result.get("probe_observed_at"):
        return "not-executed"
    if result.get("probe_stale") is True:
        return "stale"
    return "failed" if result.get("state") == "fail" else "observed"


def build_reconciled_service_health(
    services: list[CatalogRoute],
    *,
    public_results: list[dict[str, Any]],
    internal_results: list[dict[str, Any]],
    runtime: TrueNASRuntimeSnapshot | None,
    tunnels: Iterable[CloudflareTunnelObservation],
    runtime_bindings: Mapping[str, RuntimeBinding] | None = None,
    cloudflare_stale: bool = False,
    cloudflare_status_confirmed: bool | None = True,
    cloudflare_warning: str | None = None,
    checked_at: str | None = None,
    internal_probes_enabled: bool | None = None,
) -> list[dict[str, Any]]:
    """Reconcile runtime, direct/LAN and edge evidence for each declared service."""
    direct_by_url = {normalized: result for result in public_results if (normalized := _normalized_url(str(result.get("url") or ""))) is not None}
    # F14 (16/11): the probe URL carries probePath, so a URL-only join missed those routes and showed unknown.
    direct_by_id = {str(result.get("id")): result for result in public_results if result.get("id")}
    internal_by_id = {str(result.get("id")): result for result in internal_results if result.get("id")}
    tunnels_by_host = _tunnel_by_hostname(tunnels)
    rows: list[dict[str, Any]] = []
    for service in services:
        # Navigation/health identity only; public exposure still needs a public route.
        endpoint_url = service.url or f"https://{service.service_id}.albandrieu.com"
        url = _normalized_url(endpoint_url)
        direct_result = direct_by_id.get(service.service_id) or (direct_by_url.get(url) if url else None)
        internal_result = internal_by_id.get(service.service_id)
        binding = (runtime_bindings or {}).get(service.service_id)
        app = _runtime_app_for_service(service, runtime, binding)
        runtime_health = None if runtime is not None and runtime.stale else _runtime_state(app)
        primary_container_state = _primary_container_state(app, service, binding)
        primary_container_issue = (
            runtime is not None and runtime.reachable and not runtime.stale and primary_container_state is not None and primary_container_state not in _RUNNING_APP_STATES
        )
        runtime_missing = _runtime_binding_missing(binding, runtime, app)
        container_identity_drift = bool(
            service.service_id == "openwebui"
            and binding is not None
            and binding.app_id == "openwebui"
            and binding.container_service == "openwebui"
            and app is not None
            and app.containers
            and not any(container.service_name == "openwebui" for container in app.containers)
            and any(container.service_name == "open-webui" for container in app.containers)
            and runtime is not None
            and not runtime.stale,
        )
        tunnel_evidence = tunnels_by_host.get(_hostname(endpoint_url) or "")
        tunnel_status = str(tunnel_evidence.get("tunnel_status")) if tunnel_evidence and tunnel_evidence.get("tunnel_status") is not None else None
        tunnel_health = None if not service.public or service.external_hosted or cloudflare_stale or cloudflare_status_confirmed is False else _tunnel_state(tunnel_status)
        direct_stale = bool(direct_result and direct_result.get("probe_stale") is True)
        direct_health = str(direct_result.get("state")) if direct_result and not direct_stale else None
        internal_stale = bool(internal_result and internal_result.get("probe_stale") is True)
        internal_health = str(internal_result.get("state")) if internal_result and not internal_stale else None
        application_error = bool(
            direct_result and not direct_stale and direct_result.get("application_error"),
        )
        state = reconcile_service_state(
            direct=direct_health,
            internal=internal_health,
            runtime=runtime_health,
            tunnel=tunnel_health,
            external=service.public,
            direct_http_status=int(direct_result.get("http_status", 0)) if direct_result and not direct_stale else 0,
            application_error=application_error,
            runtime_missing=runtime_missing,
            origin_error=bool(
                direct_result and not direct_stale and direct_result.get("origin_reached") is True and int(direct_result.get("http_status") or 0) >= 500,
            ),
        )
        # A TrueNAS app may be RUNNING while its actual main container exited.
        # Do not mark it OK without fresh evidence of a running primary workload.
        if (primary_container_issue or container_identity_drift) and state == "ok":
            state = "warn"
        observed_at, age, stale = _freshness(
            checked_at=checked_at,
            direct_result=direct_result if not direct_stale else None,
            internal_result=internal_result if not internal_stale else None,
            runtime=runtime,
            app=app,
            tunnel_evidence=tunnel_evidence,
        )
        row: dict[str, Any] = {
            "id": service.service_id,
            # Catalog join key: Backstage entity ref plus route name.
            "entity_ref": service.entity_ref,
            "route": service.route,
            "name": service.name,
            "url": url or endpoint_url,
            "url_derived": service.url is None,
            "probe_path": service.probe_path,
            "observed_probe_url": direct_result.get("url") if direct_result and not direct_stale else None,
            # Declared configuration, not a successful probe or public URL.
            # Used only by the detailed homelab diagnostics projection.
            "internal_endpoint_url": (
                f"{'https' if service.backend_tls else 'http'}://{service.backend_host}:{service.backend_port}"
                if service.backend_host and service.backend_port is not None
                else None
            ),
            "reachable": bool(
                direct_result and not direct_stale and direct_result.get("reachable"),
            ),
            "http_status": (int(direct_result.get("http_status", 0)) if direct_result and not direct_stale else 0),
            "state": state,
            "tls_trusted": (direct_result.get("tls_trusted") if direct_result and not direct_stale else None),
            "direct_state": direct_health,
            "internal_state": internal_health,
            "internal_probe_execution": _lan_probe_execution(
                service,
                internal_result,
                enabled=internal_probes_enabled,
            ),
            "internal_probe_stale": internal_stale,
            "direct_probe_stale": direct_stale,
            "exposure_intent": "public" if service.public else "internal",
            "tunnel_secure": service.cloudflare_edge,
            "external_hosted": service.external_hosted,
            "api_declared": service.api_declared,
            "protocol": service.protocol,
            "access_required": service.access_required,
            "unexpected_tunnel_route": bool(not service.public and tunnel_evidence is not None),
            "runtime_state": app.state if app else None,
            "runtime_app": app.app_id if app else None,
            "runtime_primary_container_state": primary_container_state,
            "runtime_primary_container_issue": bool(primary_container_issue),
            "runtime_container_identity_drift": container_identity_drift,
            "runtime_reachable": runtime.reachable if runtime else None,
            "runtime_missing": runtime_missing,
            "observed_at": observed_at,
            "observation_age_seconds": age,
            "observation_stale": stale,
        }
        for prefix, result in (("direct", direct_result), ("internal", internal_result)):
            for source_key, target_key in (
                ("probe_source", f"{prefix}_probe_source"),
                ("probe_observed_at", f"{prefix}_probe_observed_at"),
                ("probe_age_seconds", f"{prefix}_probe_age_seconds"),
                ("probe_refresh_error", f"{prefix}_probe_refresh_error"),
            ):
                row[target_key] = result.get(source_key) if result else None
        row.update(
            _probe_clock(
                direct_result if not direct_stale else None,
                internal_result if not internal_stale else None,
            )
            # Runtime/tunnel-only rows: their observation age under the same
            # retention as probe evidence; a stale observation gets no clock.
            or observation_clock(observed_at, stale=stale),
        )
        _enrich_service_row(
            row,
            service=service,
            runtime=runtime,
            cloudflare_stale=cloudflare_stale,
            cloudflare_status_confirmed=cloudflare_status_confirmed,
            cloudflare_warning=cloudflare_warning,
            tunnel_evidence=tunnel_evidence,
            direct_result=direct_result if not direct_stale else None,
        )
        if service.retired:
            row.update(
                state="unknown",
                lifecycle_state="retired",
                operational_state="retired",
                skipped=True,
                reason="Retired by operator; historical catalog entry, not monitored",
                reachable=None,
                http_status=0,
                direct_state=None,
                internal_state=None,
                internal_probe_execution="disabled",
                runtime_missing=False,
            )
        rows.append(row)
    return rows
