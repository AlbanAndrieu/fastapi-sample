"""Cloud → TrueNAS WAN evidence; no new probe, target, or LAN credential."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
import hmac
from ipaddress import ip_address
import json
import os
import secrets
from typing import Any, Literal

from fastapi import FastAPI, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from nabla.api.catalog_routes import CatalogRoute
from nabla.api.public_status_relay import HEADER, MAX_ROWS, sign
from nabla.api.runtime_environment import fastapi_cloud_runtime_detected, homelab_runtime_detected
from nabla.utils.environment import env_bool

PATH = "/federation/cloud-external-status"
DOMAIN = b"nabla:cloud-external-status:v1\x00"
TTL = timedelta(seconds=4500)
MAX_BODY = 128 * 1024
State = Literal["pass", "warn", "fail", "denied", "not_run", "not_applicable", "unknown"]
Reason = Literal["observed", "not_sampled", "cached", "stale", "deadline", "relayed", "blocked", "inactive", "ambiguous"]


class Axes(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dns: State = "not_run"
    tcp: State = "not_run"
    tls: State = "not_run"
    http: State = "not_run"
    tunnel: State = "unknown"
    access: State = "unknown"
    token: State = Field(default="unknown")
    policy: State = "unknown"


class Slot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    entity_ref: str = Field(pattern=r"^(?:api|component|domain|group|resource|system):[a-z0-9-]+/[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=200)
    route: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=128)
    service_id: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=128)
    access_expected: bool
    reason: Reason
    observed_at: datetime | None
    axes: Axes

    @model_validator(mode="after")
    def evidence_consistency(self) -> Slot:
        if (self.reason == "observed") != (self.observed_at is not None):
            raise ValueError("observation timestamp must match reason")
        if self.reason != "observed" and self.axes != Axes():
            raise ValueError("unobserved slot must not claim evidence")
        return self


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["cloud-external-status/v1"] = "cloud-external-status/v1"
    vantage: Literal["fastapi-cloud"] = "fastapi-cloud"
    audience: Literal["truenas"] = "truenas"
    catalogRevision: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    batch_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    observed_at: datetime
    expires_at: datetime
    eligible: int = Field(ge=1, le=MAX_ROWS)
    observed: int = Field(ge=1, le=MAX_ROWS)
    slots: tuple[Slot, ...] = Field(min_length=1, max_length=MAX_ROWS)

    @model_validator(mode="after")
    def consistent(self) -> Batch:
        identities = {(slot.entity_ref, slot.route) for slot in self.slots}
        if len(identities) != len(self.slots) or len({slot.service_id for slot in self.slots}) != len(self.slots):
            raise ValueError("duplicate canonical identity")
        if self.eligible != len(self.slots) or self.observed != sum(slot.reason == "observed" for slot in self.slots):
            raise ValueError("invalid coverage")
        if self.observed_at.tzinfo is None or self.expires_at.tzinfo is None or self.expires_at - self.observed_at != TTL:
            raise ValueError("invalid batch timestamps")
        if any(slot.observed_at is not None and (slot.observed_at.tzinfo is None or not self.observed_at - TTL < slot.observed_at <= self.observed_at) for slot in self.slots):
            raise ValueError("invalid observation age")
        return self


def _global_dns(row: dict[str, Any]) -> bool:
    addresses = row.get("dns_resolved")
    if row.get("dns_state") != "ok":
        return not addresses
    try:
        return isinstance(addresses, list) and bool(addresses) and all(isinstance(address, str) and ip_address(address).is_global for address in addresses)
    except ValueError:
        return False


def _axes(row: dict[str, Any], route: CatalogRoute) -> Axes:
    dns_state = row.get("dns_state")
    dns: State = "pass" if dns_state == "ok" else "fail" if dns_state == "fail" else "not_run"
    if dns != "pass":
        # Without a verified global DNS answer, never export HTTP/TLS success.
        return Axes(dns=dns)
    tls: State = "pass" if row.get("tls_trusted") is True else "fail" if row.get("tls_trusted") is False else "not_run"
    access: State = "unknown" if route.access_required else "not_applicable"
    service_auth_state: State = "unknown" if route.access_required else "not_applicable"
    if route.access_required:
        if row.get("cloudflare_default_deny") is True:
            access = "warn"
        elif row.get("cloudflare_access_signal") is True:
            access = "denied"
        if row.get("cloudflare_service_token_rejected") is True:
            service_auth_state = "fail"
        elif row.get("cloudflare_service_token_access_passed") is True:
            service_auth_state = "pass"
    # No TCP, tunnel or policy inference from a successful HTTP response.
    return Axes(dns=dns, tls=tls, http=_http_axis(row, route, tls), access=access, token=service_auth_state)


def _http_axis(row: dict[str, Any], route: CatalogRoute, tls: State) -> State:
    http: State = "not_run"
    status = row.get("http_status")
    if not route.access_required or row.get("origin_reached") is True:
        if type(status) is int and 200 <= status < 400:
            http = "fail" if row.get("state") == "fail" else "pass"
        elif type(status) is int and 400 <= status <= 599:
            http = "fail"
        elif row.get("reachable") is False and tls != "fail":
            http = "fail"
    return http


def _origin_observation(route: CatalogRoute, row: dict[str, Any], now: datetime) -> tuple[Reason, datetime | None, Axes]:
    if row.get("url") != route.public_https_probe_url or row.get("probe_blocked") is True or not _global_dns(row):
        return "blocked", None, Axes()
    stamp = row.get("probe_observed_at")
    try:
        parsed = datetime.fromisoformat(stamp) if isinstance(stamp, str) else None
    except ValueError:
        parsed = None
    if parsed is None or parsed.tzinfo is None or parsed > now:
        return "not_sampled", None, Axes()
    if parsed <= now - TTL:
        return "stale", None, Axes()
    axes = _axes(row, route)
    if not any(value in {"pass", "warn", "fail", "denied"} for value in axes.model_dump().values()):
        return "not_sampled", None, Axes()
    return "observed", parsed, axes


def _slot(route: CatalogRoute, rows: list[dict[str, Any]], now: datetime) -> Slot:
    reason: Reason = "not_sampled"
    observed = None
    axes = Axes()
    if route.lifecycle in {"planned", "disabled", "retired"}:
        reason = "inactive"
    elif len(rows) > 1:
        reason = "ambiguous"
    elif rows:
        row = rows[0]
        if row.get("probe_stale") is True:
            reason = "stale"
        elif row.get("probe_source") != "origin" or row.get("probe_stale") is not False:
            reasons: dict[str, Reason] = {"memory": "cached", "deadline": "deadline", "relay": "relayed"}
            source = row.get("probe_source")
            reason = reasons.get(source if isinstance(source, str) else "", "not_sampled")
        else:
            reason, observed, axes = _origin_observation(route, row, now)
    return Slot(entity_ref=route.entity_ref, route=route.route, service_id=route.service_id, access_expected=route.access_required, reason=reason, observed_at=observed, axes=axes)


def build_batch(routes: Sequence[CatalogRoute], rows: Sequence[dict[str, Any]], *, now: datetime) -> Batch | None:
    """Project only catalog-bound, direct Cloud observations; never copy raw evidence."""
    candidates = [route for route in routes if route.public_https_probe_url is not None]
    revisions = {route.catalog_revision for route in candidates}
    if len(revisions) != 1 or None in revisions or not 1 <= len(candidates) <= MAX_ROWS:
        return None
    revision = next(iter(revisions))
    if revision is None:
        return None
    by_id: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if isinstance(row.get("id"), str):
            by_id.setdefault(row["id"], []).append(row)
    slots = tuple(_slot(route, by_id.get(route.service_id, []), now) for route in candidates)
    observed = sum(slot.reason == "observed" for slot in slots)
    if not observed:
        return None
    return Batch(catalogRevision=revision, batch_id=secrets.token_hex(16), observed_at=now, expires_at=now + TTL, eligible=len(slots), observed=observed, slots=slots)


def encode(batch: Batch, key: str) -> tuple[bytes, str]:
    raw = batch.model_dump_json().encode()
    if len(key) < 32 or len(raw) > MAX_BODY:
        raise ValueError("invalid signing key or batch size")
    return raw, sign(raw, key, domain=DOMAIN)


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate JSON field")
        result[name] = value
    return result


def decode_signed_batch(raw: bytes, signature: str, key: str) -> Batch:
    """Validate a signed envelope without resetting its original timestamps."""
    if len(key) < 32 or len(raw) > MAX_BODY or not hmac.compare_digest(sign(raw, key, domain=DOMAIN), signature):
        raise ValueError("invalid signature or size")
    decoded = json.loads(raw, object_pairs_hook=_unique_pairs)
    batch = Batch.model_validate_json(raw, strict=True)
    if set(decoded) != set(Batch.model_fields) or any(set(slot) != set(Slot.model_fields) or set(slot["axes"]) != set(Axes.model_fields) for slot in decoded["slots"]):
        raise ValueError("incomplete schema")
    return batch


def verify_batch(raw: bytes, signature: str, key: str, *, routes: Sequence[CatalogRoute], now: datetime, previous: Batch | None = None) -> Batch:
    """Validate before storage, including direction, completeness, revision and replay watermark."""
    batch = decode_signed_batch(raw, signature, key)
    expected = {(route.entity_ref, route.route, route.service_id, route.access_required) for route in routes if route.public_https_probe_url}
    revisions = {route.catalog_revision for route in routes if route.public_https_probe_url}
    actual = {(slot.entity_ref, slot.route, slot.service_id, slot.access_expected) for slot in batch.slots}
    if revisions != {batch.catalogRevision} or expected != actual:
        raise ValueError("catalog identity or revision mismatch")
    if not batch.observed_at <= now + timedelta(seconds=60) or not now < batch.expires_at:
        raise ValueError("expired or future batch")
    if previous is not None and (batch.batch_id == previous.batch_id or batch.observed_at <= previous.observed_at):
        raise ValueError("replayed or out-of-order batch")
    return batch


# One process-local snapshot, written only by the existing health refresh.
_cache: dict[str, Batch] = {}


def _credentials() -> tuple[str, str] | None:
    if not env_bool("CLOUD_EXTERNAL_STATUS_RELAY_ENABLED") or homelab_runtime_detected() or not fastapi_cloud_runtime_detected():
        return None
    token = os.getenv("CLOUD_EXTERNAL_RELAY_READ_TOKEN", "")
    key = os.getenv("CLOUD_EXTERNAL_RELAY_SIGNING_KEY", "")
    if min(len(token), len(key)) < 32 or hmac.compare_digest(token.encode(), key.encode()):
        return None
    return token, key


def capture(routes: Sequence[CatalogRoute], rows: Sequence[dict[str, Any]], *, checked_at: str) -> None:
    """Optional producer; an invalid snapshot must never impair the local health board."""
    if _credentials() is None:
        return
    try:
        batch = build_batch(routes, rows, now=datetime.fromisoformat(checked_at))
        if batch is not None:
            _cache["latest"] = batch
    except (ValueError, TypeError):
        return


def register_routes(app: FastAPI) -> None:
    @app.get(PATH, include_in_schema=False)
    async def read(request: Request) -> Response:
        credentials = _credentials()
        headers = {"Cache-Control": "no-store"}
        if credentials is None:
            return Response(status_code=404, headers=headers)
        token, key = credentials
        supplied = request.headers.getlist("authorization")
        if len(supplied) != 1 or not hmac.compare_digest(supplied[0].encode(), ("Bearer " + token).encode()):
            return Response(status_code=401, headers=headers)
        batch = _cache.get("latest")
        if batch is None or batch.expires_at <= datetime.now(UTC):
            return Response(status_code=503, headers=headers)
        try:
            raw, signature = encode(batch, key)
        except ValueError:
            return Response(status_code=503, headers=headers)
        return Response(content=raw, media_type="application/json", headers={**headers, HEADER: signature})
