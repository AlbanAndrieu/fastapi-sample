"""Private synthetic proxy aggregate contract. Not an HTTP endpoint."""

from __future__ import annotations

from typing import Any

COUNTERS = ("localResponses", "markerBlocked", "policyBlocked", "upstreamDenied")
KEYS = frozenset(("schemaVersion", "sensor", "scope", "limitReached", *COUNTERS))
MAX_EVENTS = 100_000


def project_proxy_summary(payload: object) -> dict[str, Any]:
    """Validate fixed counters; never promote an observation to an attestation."""
    if not isinstance(payload, dict) or set(payload) != KEYS:
        raise ValueError("invalid proxy aggregate keys")
    if (
        type(payload["schemaVersion"]) is not int
        or payload["schemaVersion"] != 1
        or payload["sensor"] != "mitmproxy"
        or payload["scope"] != "synthetic-lab"
        or type(payload["limitReached"]) is not bool
    ):
        raise ValueError("invalid proxy aggregate identity")
    counts = {key: payload[key] for key in COUNTERS}
    if any(type(value) is not int or value < 0 for value in counts.values()):
        raise ValueError("invalid proxy counters")
    total = sum(counts.values())
    if total > MAX_EVENTS or (payload["limitReached"] and total != MAX_EVENTS):
        raise ValueError("inconsistent proxy event budget")
    return {
        "schemaVersion": 1,
        "sensor": "mitmproxy",
        "scope": "synthetic-lab",
        **counts,
        "limitReached": payload["limitReached"],
        "status": "OBSERVED_NOT_CERTIFIED",
        "provenanceVerified": False,
        "isolationVerified": False,
        "publicationAuthorized": False,
    }
