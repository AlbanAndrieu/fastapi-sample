"""LAN-only read of the TrueNAS FastAPI audit snapshot.

nabla-compose ``scripts/truenas/collect-fastapi-audit-snapshot.py`` runs the
read-only TrueNAS diagnostics and writes a closed aggregate. The external daily
audit reads it with a browser on the LAN, without a key: the route therefore
answers only a direct LAN request (private peer, private IP-literal Host, no
proxy provenance header). Cloudflare Tunnel, Traefik and FastAPI Cloud always
get 404. The file is re-projected here so a tampered or future snapshot can
never disclose more than the v1 contract (verdicts, counts, identifiers).
"""

from __future__ import annotations

from datetime import UTC, datetime
from ipaddress import ip_address
import json
import os
from pathlib import Path
import re
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response

SCHEMA = "nabla-fastapi-audit-snapshot/v1"
ROUTE = "/api/audit/snapshot"
MAX_BYTES = 64 * 1024
STALE_AFTER_SECONDS = 26 * 3600
VERDICTS = ("PASS", "FAIL", "DENIED", "UNVERIFIED", "NOT_RUN")
OVERALL = ("PASS", "FAIL", "INCOMPLETE")
IDENTIFIER = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
SHA = re.compile(r"^[0-9a-f]{40}$")
_PROXY_HEADERS = (
    "x-forwarded-for",
    "x-forwarded-host",
    "cf-connecting-ip",
    "cf-ray",
    "forwarded",
    "x-real-ip",
    "cf-access-jwt-assertion",
)
_HEADERS = {
    "Cache-Control": "no-store, max-age=0",
    "Pragma": "no-cache",
    "X-Robots-Tag": "noindex, nofollow",
}


def snapshot_path() -> Path | None:
    raw = os.getenv("AUDIT_SNAPSHOT_FILE", "").strip()
    return Path(raw) if raw else None


def _private(value: str) -> bool:
    try:
        address = ip_address(value)
    except ValueError:
        return False
    return address.is_private or address.is_loopback


def _host_literal(host: str) -> str:
    host = host.strip()
    if host.startswith("["):
        return host[1 : host.find("]")] if "]" in host else ""
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def direct_lan_request(request: Request) -> bool:
    """Peer, Host and headers must all show a direct LAN read, not a proxied one."""
    if any(request.headers.get(name) for name in _PROXY_HEADERS):
        return False
    client = request.client
    if client is None or not _private(client.host):
        return False
    return _private(_host_literal(request.headers.get("host", "")))


def _identifiers(values: object) -> list[str]:
    if not isinstance(values, list):
        return []
    return sorted({v for v in values if isinstance(v, str) and IDENTIFIER.fullmatch(v)})[:40]


def _counts(values: object) -> dict[str, int]:
    if not isinstance(values, dict):
        return {}
    return {k: v for k, v in values.items() if k in VERDICTS and isinstance(v, int) and not isinstance(v, bool) and v >= 0}


def _ints(details: dict, keys: tuple[str, ...]) -> dict[str, int]:
    return {k: details[k] for k in keys if isinstance(details.get(k), int) and not isinstance(details.get(k), bool)}


def _details(raw: object) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    for key in ("decision", "state"):
        if isinstance(raw.get(key), str) and IDENTIFIER.fullmatch(raw[key]):
            out[key] = raw[key]
    # SHA immuable de l'image observée : prouve la révision déployée, pas seulement la version.
    if isinstance(raw.get("build_revision"), str) and SHA.fullmatch(raw["build_revision"]):
        out["build_revision"] = raw["build_revision"]
    if isinstance(raw.get("complete"), bool):
        out["complete"] = raw["complete"]
    for key in ("failing_components", "critical_failures"):
        if key in raw:
            out[key] = _identifiers(raw[key])
    if "verdict_counts" in raw:
        out["verdict_counts"] = _counts(raw["verdict_counts"])
    out.update(_ints(raw, ("up", "down", "unverified")))
    return out


def _check(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not IDENTIFIER.fullmatch(raw["id"]) or raw.get("verdict") not in VERDICTS:
        return None
    check: dict[str, Any] = {"id": raw["id"], "verdict": raw["verdict"]}
    if isinstance(raw.get("reason"), str) and IDENTIFIER.fullmatch(raw["reason"]):
        check["reason"] = raw["reason"]
    if isinstance(raw.get("exit_code"), int) and not isinstance(raw.get("exit_code"), bool):
        check["exit_code"] = raw["exit_code"]
    if isinstance(raw.get("duration_s"), (int, float)) and not isinstance(raw.get("duration_s"), bool):
        check["duration_s"] = float(raw["duration_s"])
    details = _details(raw.get("details"))
    if details:
        check["details"] = details
    return check


def project_snapshot(raw: object, now: datetime) -> dict[str, Any]:
    """Keep only the v1 contract; raise ValueError on anything else."""
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA or raw.get("read_only") is not True:
        raise ValueError("unsupported snapshot")
    generated = datetime.fromisoformat(str(raw.get("generated_at", "")).replace("Z", "+00:00"))
    if generated.tzinfo is None:
        raise ValueError("naive timestamp")
    checks = [c for c in (_check(item) for item in raw.get("checks") or []) if c][:20]
    age = int((now - generated).total_seconds())
    sha = raw.get("checkout_sha")
    return {
        "schema": SCHEMA,
        "generated_at": generated.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "age_seconds": age,
        "stale": age > STALE_AFTER_SECONDS or age < -300,
        "checkout_sha": sha if isinstance(sha, str) and SHA.fullmatch(sha) else None,
        "overall": raw.get("overall") if raw.get("overall") in OVERALL else "INCOMPLETE",
        "verdict_counts": _counts(raw.get("verdict_counts")),
        "checks": checks,
    }


def load_snapshot(path: Path, now: datetime) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("snapshot missing")
    with path.open("rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("snapshot too large")
    return project_snapshot(json.loads(data), now)


def register_audit_snapshot_route(app: FastAPI) -> None:
    @app.get(ROUTE, include_in_schema=False)
    async def get_audit_snapshot(request: Request, response: Response) -> dict[str, Any]:
        """Redacted TrueNAS diagnostics aggregate for the external daily audit."""
        path = snapshot_path()
        # Same 404 for "disabled" and "not a direct LAN read": no oracle.
        if path is None or not direct_lan_request(request):
            raise HTTPException(status_code=404, detail="Not found")
        response.headers.update(_HEADERS)
        try:
            return load_snapshot(path, datetime.now(UTC))
        except (OSError, ValueError, json.JSONDecodeError):
            raise HTTPException(
                status_code=503,
                detail="Audit snapshot unavailable",
                headers=_HEADERS,
            ) from None
