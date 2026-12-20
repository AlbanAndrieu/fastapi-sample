"""Pure TrueNAS health helpers shared by the homelab probe orchestrator."""

from __future__ import annotations

import os
from typing import Any, Literal

from nabla.api.edge_provider import pfsense_retired
from nabla.api.runtime_environment import homelab_runtime_detected
from nabla.integrations.truenas_client import truenas_url

HealthState = Literal["ok", "warn", "fail"]
_DEFAULT_TRUENAS_LAN_HOST = "172.17.0.24"
_DEFAULT_TRUENAS_LAN_PORT = 7000


def truenas_internal_target() -> tuple[str, int]:
    """Return the explicit LAN address used for appliance liveness."""
    host = os.getenv("TRUENAS_LAN_HOST", _DEFAULT_TRUENAS_LAN_HOST).strip()
    raw_port = os.getenv(
        "TRUENAS_LAN_PORT",
        str(_DEFAULT_TRUENAS_LAN_PORT),
    ).strip()
    try:
        port = int(raw_port)
    except ValueError:
        port = _DEFAULT_TRUENAS_LAN_PORT
    return host or _DEFAULT_TRUENAS_LAN_HOST, port


def truenas_state(
    public_result: dict[str, Any],
    internal_result: dict[str, Any] | None,
    api_result: dict[str, Any] | None = None,
    *,
    wan_tls_reachable: bool | None = None,
) -> HealthState:
    """Combine public, internal and API evidence into one TrueNAS health state."""
    public_state = public_result.get("state")
    internal_state = internal_result.get("state") if internal_result else None
    api_reachable = api_result.get("reachable") if api_result else None
    # Host liveness and authenticated management capability are separate
    # signals. A failed API/WebSocket probe must not claim the appliance itself
    # is down while the HTTPS listener is still reachable.
    if public_state == "fail" and (internal_state == "ok" or api_reachable is True or wan_tls_reachable is True):
        return "warn"
    if public_state == "fail":
        return "fail"
    if api_reachable is False or internal_state == "fail":
        return "warn"
    if public_state == "warn":
        return "warn"
    return "ok"


def truenas_appliance_state(
    public_result: dict[str, Any],
    internal_result: dict[str, Any] | None,
    api_result: dict[str, Any] | None = None,
) -> HealthState:
    """Rate appliance liveness independently from the public WAN ingress."""
    internal_state = internal_result.get("state") if internal_result else None
    api_reachable = api_result.get("reachable") if api_result else None
    public_state = public_result.get("state")

    if api_reachable is True or internal_state == "ok":
        return "ok"
    if api_reachable is False and internal_state == "fail":
        return "fail"
    if public_state == "ok":
        return "warn" if api_reachable is False or internal_state == "fail" else "ok"
    return "warn" if api_reachable is False or internal_state == "fail" else "fail"


def truenas_public_ingress_state(
    public_result: dict[str, Any],
    diagnostics: dict[str, Any] | None,
) -> HealthState:
    """Rate the pfSense/HAProxy :7000 ingress without using API success."""
    public_state = str(public_result.get("state") or "").strip().lower()
    stages = diagnostics.get("stages", []) if isinstance(diagnostics, dict) else []
    tls_id = "wan_tls" if any(stage.get("id") == "wan_tls" for stage in stages) else "tls"
    tls_stage = next(
        (stage for stage in stages if stage.get("id") == tls_id),
        None,
    )
    tls_state = str(tls_stage.get("state") or "") if isinstance(tls_stage, dict) else ""

    if public_state == "ok" and tls_state in {"", "ok"}:
        return "ok"
    if public_state == "fail" and tls_state == "ok":
        return "warn"
    if public_state == "fail":
        return "fail"
    if tls_state in {"fail", "blocked"}:
        return "warn"
    return "warn"


def truenas_out_of_observer_scope() -> bool:
    """Hors LAN après le retrait de pfSense/HAProxy :7000 : aucune voie vers TrueNAS (règle de probe_truenas)."""
    return not homelab_runtime_detected() and pfsense_retired()


def truenas_out_of_scope_check() -> dict[str, Any]:
    """Contrôle non exécuté par conception : ni panne ni succès, l'état vient du Relay signé."""
    return {
        "name": "TrueNAS HTTPS",
        "reachable": None,
        "skipped": True,
        "observer_scope": "out_of_scope",
        "reason": "Out of reach of this observer: off-LAN runtime and pfSense/HAProxy WAN :7000 retired. TrueNAS states arrive via the signed Relay (see Homelab probe fan-out).",
    }


async def homelab_healthz_probe_rows() -> list[tuple[str, str, str, str | None]]:
    """Return only the primary TrueNAS HTTPS check for legacy global health.

    Per-service homelab reachability is sampled, cached and reconciled by
    ``build_homelab_health_payload``. Re-probing every public homelab endpoint
    here made those services compete with core dependencies for one 8-second
    aggregate budget and produced false ``deadline`` failures.
    """
    if truenas_out_of_observer_scope():
        return []
    return [("albandrieu_truenas", truenas_url().rstrip("/") + "/", "TrueNAS HTTPS", None)]
