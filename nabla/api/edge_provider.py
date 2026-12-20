"""Explicit edge-provider transition; legacy pfSense code remains available."""

from __future__ import annotations

import os


def active_edge_provider() -> str:
    """Switch only observed checks; never infer a router from a DNS alias."""
    # pfSense est retiré depuis le 18/11/2026 : la Freebox est la bordure par défaut,
    # pfSense ne revient que sur demande explicite (NETWORK_EDGE_PROVIDER=pfsense).
    configured = os.environ.get("NETWORK_EDGE_PROVIDER", "freebox").strip().lower()
    return configured if configured in {"pfsense", "freebox"} else "freebox"


def pfsense_retired() -> bool:
    return active_edge_provider() == "freebox"
