# ruff: noqa: PLC0415, PLW0603 -- imports stay lazy to avoid cycles; relay state is process-local.
"""Signed, bounded service-state relay from TrueNAS to FastAPI Cloud.

Only a minimised, timestamped set of states crosses the trust boundary,
plus optional bounded enum/integer details (never free text, host, URL or port).
No caller-supplied targets or authenticated LAN data are returned to clients.
"""

from __future__ import annotations

import asyncio
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import time
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import httpx

from nabla.api.public_status_relay_clock import next_wake
from nabla.api.public_status_relay_coverage import hold_reason
from nabla.api.runtime_environment import fastapi_cloud_runtime_detected, homelab_runtime_detected
from nabla.api.site_health_visibility import entity_row_ids, inactive_entity_refs
from nabla.config_settings import get_settings

PATH = "/federation/services"
HEADER = "x-nabla-federation-signature"
_DOMAIN = b"nabla:public-service-status:v1\x00"
_REDIS_KEY = "nabla:public-status:v1:latest"
# 64 Kio : lignes détaillées et images observées. Un Cloud plus ancien plafonne à
# 32 Kio, mais il refuse de toute façon les détails (TRUENAS_SERVICE_STATUS_RELAY_SEND_DETAIL).
MAX_BODY = 65536
# Le plus long silence entre deux créneaux est 1 h (2 h la nuit du passage à
# l'heure d'hiver). TTL inchangé (12,5 h) : une preuve survit au créneau suivant
# et à ~11 créneaux manqués (panne TrueNAS), affichée "stale" puis UNKNOWN.
TTL = 45000
# Reste 900 : Site Alban rejette tout le DTO si une observation truenas-relay
# "fresh" a ageSeconds >= 900 (lib/siteHealthV2.ts). Entre deux créneaux
# horaires, une preuve devient donc "stale" après 15 min.
FRESH_SECONDS = 900  # Older relayed evidence is displayed "stale", never "fresh".
MAX_ROWS = 300  # TrueNAS confirmed 118 of 217 public services on 26/11.
_MIN_GAP = 300.0
_DAILY_SENDS = 48  # 24 créneaux, chacun garde son unique retry.
_REF = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_REVISION = re.compile(r"^sha256:[0-9a-f]{64}$")
_SIGNATURE = re.compile(r"^sha256=[0-9a-f]{64}$")
# "inactive": déclaré mais pas déployé sur TrueNAS (planned, disabled, retired).
# Seul TrueNAS l'observe ; Cloud retire alors le service de sa vue publique.
_STATES = frozenset({"ok", "warn", "fail", "scheduled", "unknown", "inactive"})
# Détails optionnels d'une ligne (v1 rétrocompatible) : énumérations et entiers
# bornés uniquement. Aucun texte libre ne traverse la frontière : pas d'IP,
# d'URL, de port, de nom d'hôte ni de message d'erreur brut.
_PROBE_STATES = frozenset({"ok", "warn", "fail", "unknown", "scheduled"})
_RUNTIME_STATES = frozenset({"RUNNING", "HEALTHY", "UNHEALTHY", "STARTING", "DEPLOYING", "STOPPED", "EXITED", "FAILED", "CRASHED"})


def _member(allowed: frozenset[str]) -> Callable[[object], bool]:
    return lambda value: isinstance(value, str) and value in allowed


_DETAIL: dict[str, Callable[[object], bool]] = {
    "http": lambda value: type(value) is int and 100 <= value <= 599,
    "ms": lambda value: type(value) is int and 0 <= value <= 120000,
    "tls": lambda value: type(value) is bool,
    "direct": _member(_PROBE_STATES),
    "lan": _member(_PROBE_STATES),
    "runtime": _member(_RUNTIME_STATES),
    "lifecycle": _member(frozenset({"planned", "disabled"})),
    "schedule": _member(frozenset({"night"})),
    "exposure": _member(frozenset({"public", "internal"})),
}
_ROW_KEYS = frozenset({"id", "state", "age"})
_PAYLOAD_KEYS = frozenset({"v", "catalogRevision", "observed_at", "expires_at", "nonce", "services"})
# Images observées par TrueNAS (clé optionnelle "images") : référence d'entité
# complète, image publique « repo:tag » et/ou « @sha256 », âge de l'observation.
_ENTITY_REF = re.compile(r"^(?:component|resource|api):[a-z0-9-]{1,63}/[a-z0-9]+(?:-[a-z0-9]+)*$")
_IMAGE_REF = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,199}(?::[A-Za-z0-9._-]{1,128})?(?:@sha256:[a-f0-9]{64})?$")
# Registres publics seulement : un registre privé (IP, nom LAN, port) ne traverse jamais.
_PUBLIC_REGISTRIES = frozenset(
    {"docker.io", "ghcr.io", "quay.io", "lscr.io", "gcr.io", "registry.k8s.io", "mcr.microsoft.com", "public.ecr.aws", "codeberg.org", "registry.gitlab.com"},
)


def relay_image_ok(value: object) -> bool:
    """Image publique et épinglée (tag ou digest) ; sans registre privé, identifiant ni variable."""
    if not isinstance(value, str) or len(value) > 300 or not _IMAGE_REF.fullmatch(value):
        return False
    # L'expression régulière interdit « : » dans le dépôt : un registre « hôte:port » est déjà refusé.
    repository, colon, _tag = value.split("@", 1)[0].partition(":")
    pinned = bool(colon) or "@" in value
    first, sep, _rest = repository.partition("/")
    explicit_registry = bool(sep) and ("." in first or first == "localhost")
    return pinned and (not explicit_registry or first in _PUBLIC_REGISTRIES)


def _valid_images(images: object) -> bool:
    if not isinstance(images, list) or len(images) > MAX_ROWS:
        return False
    refs: set[str] = set()
    for item in images:
        if not isinstance(item, dict) or set(item) != {"ref", "image", "age"}:
            return False
        ref = item["ref"]
        if not isinstance(ref, str) or len(ref) > 200 or not _ENTITY_REF.fullmatch(ref) or ref in refs:
            return False
        if not relay_image_ok(item["image"]) or type(item["age"]) is not int or not 0 <= item["age"] < TTL:
            return False
        refs.add(ref)
    return True


_VIEW_ATTEMPTS = 4
_VIEW_RETRY_SECONDS = 30.0  # The health board refreshes in the background.
_received: dict[str, Any] | None = None
_sent_at: deque[float] = deque()
# Un échec Redis du relais était silencieux (lecture = « 0 ligne », écriture =
# 409) : on journalise le type d'exception, au plus une fois par minute et par chemin.
_STORAGE_FAILURE_LOG_SECONDS = 60.0
_storage_failure_logged_at: dict[str, float] = {}


def _log_storage_failure(operation: str, exc: BaseException) -> None:
    now = time.monotonic()
    if now - _storage_failure_logged_at.get(operation, -_STORAGE_FAILURE_LOG_SECONDS) < _STORAGE_FAILURE_LOG_SECONDS:
        return
    _storage_failure_logged_at[operation] = now
    from nabla.utils.logger import logger

    # Jamais l'URL ni le message (peuvent contenir l'hôte ou le mot de passe).
    logger.warning("public_status_relay_storage_failed", operation=operation, error=type(exc).__name__)


_RESPONSE_HEADERS = {"Cache-Control": "private, no-store"}


def _enabled() -> bool:
    return os.getenv("TRUENAS_SERVICE_STATUS_RELAY_ENABLED", "").strip().lower() == "true"


def _send_detail() -> bool:
    """Off by default: a Cloud older than this release rejects any extra row key.

    Turn it on in TrueNAS only once Cloud accepts the optional detail keys.
    """
    return os.getenv("TRUENAS_SERVICE_STATUS_RELAY_SEND_DETAIL", "").strip().lower() == "true"


def _send_inactive() -> bool:
    """Off by default: an older Cloud rejects the whole payload on an unknown state.

    Turn it on in TrueNAS only once Cloud runs a release that accepts "inactive".
    """
    return os.getenv("TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE", "").strip().lower() == "true"


def _secret() -> str:
    configured = getattr(get_settings(), "truenas_federation_secret", None)
    value = configured.get_secret_value() if configured is not None else ""
    return value if isinstance(value, str) and len(value) >= 32 else ""


def sign(raw: bytes, secret: str, *, domain: bytes = _DOMAIN) -> str:
    return "sha256=" + hmac.new(secret.encode(), domain + raw, hashlib.sha256).hexdigest()


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse(value: object) -> datetime | None:
    if not isinstance(value, str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def build_payload(revision: str, rows: list[dict[str, Any]], *, now: datetime, images: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "v": 1,
        "catalogRevision": revision,
        "observed_at": _iso(now),
        "expires_at": _iso(now + timedelta(seconds=TTL)),
        "nonce": secrets.token_hex(16),
        "services": rows[:MAX_ROWS],
        # Clé absente sans image : le lot reste identique au schéma historique.
        **({"images": images[:MAX_ROWS]} if images else {}),
    }


def validate(payload: object, *, now: datetime) -> dict[str, Any] | None:
    if not isinstance(payload, dict) or not _PAYLOAD_KEYS <= set(payload) <= _PAYLOAD_KEYS | {"images"}:
        return None
    if "images" in payload and not _valid_images(payload["images"]):
        return None
    if type(payload["v"]) is not int or payload["v"] != 1 or not isinstance(payload["catalogRevision"], str) or not _REVISION.fullmatch(payload["catalogRevision"]):
        return None
    observed, expiry = _parse(payload["observed_at"]), _parse(payload["expires_at"])
    if observed is None or expiry is None or observed > now + timedelta(seconds=60) or observed < now - timedelta(seconds=TTL):
        return None
    if not now < expiry or not timedelta(seconds=0) < expiry - observed <= timedelta(seconds=TTL):
        return None
    if not isinstance(payload["nonce"], str) or not re.fullmatch(r"[a-f0-9]{32}", payload["nonce"]):
        return None
    return payload if _valid_rows(payload["services"]) else None


def _valid_rows(services: object) -> bool:
    if not isinstance(services, list) or not 1 <= len(services) <= MAX_ROWS:
        return False
    ids: set[str] = set()
    for row in services:
        if not isinstance(row, dict) or not _ROW_KEYS <= set(row) or not all(key in _ROW_KEYS or (key in _DETAIL and _DETAIL[key](row[key])) for key in row):
            return False
        ident = row["id"]
        if not isinstance(ident, str) or len(ident) > 128 or not _REF.fullmatch(ident) or ident in ids:
            return False
        if not isinstance(row["state"], str) or row["state"] not in _STATES or type(row["age"]) is not int or not 0 <= row["age"] < TTL:
            return False
        ids.add(ident)
    return True


def _response(status: int, code: str) -> JSONResponse:
    return JSONResponse({"state": code}, status_code=status, headers=_RESPONSE_HEADERS)


async def _redis() -> Any | None:
    if not os.getenv("REDIS_URL", "").strip():
        return None
    try:
        from nabla.api.external_probe_cache_redis import resolve_redis_client

        return resolve_redis_client()
    except (ImportError, RuntimeError):
        return None


# Compares epoch-free canonical fixed-second UTC strings lexicographically.
_CAS = """
local old = redis.call('GET', KEYS[1])
if old and cjson.decode(old).observed_at >= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
return 1
"""


async def _save(data: dict[str, Any]) -> bool:
    """Atomic shared latest-wins on Redis, memory fallback for one replica."""
    global _received
    redis = await _redis()
    if redis is not None:
        try:
            accepted = await asyncio.wait_for(
                redis.eval(_CAS, 1, _REDIS_KEY, data["observed_at"], json.dumps(data, separators=(",", ":")), TTL),
                timeout=0.5,
            )
            return bool(accepted == 1)
        except Exception as exc:
            # No permissive fallback when shared state could be inconsistent.
            _log_storage_failure("save", exc)
            return False
    if _received is not None and _received["observed_at"] >= data["observed_at"]:
        return False
    _received = data
    return True


async def _read_verified(revision: object) -> tuple[dict[str, Any] | None, float]:
    """Dernier lot signé valide pour cette révision, et son âge depuis observed_at."""
    data = None
    redis = await _redis()
    if redis is not None:
        try:
            raw = await asyncio.wait_for(redis.get(_REDIS_KEY), timeout=0.15)
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            if isinstance(raw, str) and len(raw) <= MAX_BODY:
                data = json.loads(raw)
        except Exception as exc:
            _log_storage_failure("read", exc)
            return None, 0.0
    else:
        data = _received
    verified = validate(data, now=datetime.now(timezone.utc))
    if verified is None or verified["catalogRevision"] != revision:
        return None, 0.0
    observed = _parse(verified["observed_at"])
    if observed is None:
        return None, 0.0
    # Age from the originating sample is not reset on relay/retrieval.
    return verified, max(0, (datetime.now(timezone.utc) - observed).total_seconds())


async def _read_rows(revision: str) -> tuple[list[dict[str, Any]], float]:
    """Revision-bound signed rows, ``age`` advanced from their originating sample."""
    verified, elapsed = await _read_verified(revision)
    if verified is None:
        return [], 0.0
    return [{**row, "age": int(elapsed + row["age"])} for row in verified["services"] if elapsed + row["age"] < TTL], elapsed


async def relayed_images(revision: object) -> dict[str, tuple[str, int]]:
    """Cloud seulement : {entityRef: (image observée par TrueNAS, âge d'origine)}.

    Aucune image sans consommateur activé, hors Cloud ou pour une autre révision.
    """
    if not _enabled() or not fastapi_cloud_runtime_detected() or not isinstance(revision, str):
        return {}
    verified, elapsed = await _read_verified(revision)
    images = verified.get("images", []) if verified else []
    return {item["ref"]: (item["image"], int(elapsed + item["age"])) for item in images if elapsed + item["age"] < TTL}


async def read_observations(revision: str) -> tuple[dict[str, tuple[str, int]], float]:
    """Revision-bound signed verdicts with their original per-row evidence age."""
    rows, elapsed = await _read_rows(revision)
    return {row["id"]: (row["state"], row["age"]) for row in rows}, elapsed


async def operator_relay_view(revision: str | None) -> dict[str, Any]:
    """Provenance OWNER des verdicts relayés : état et âge d'origine, jamais recalculés.

    Une preuve de FRESH_SECONDS ou plus est « stale » : l'UI ne la montre jamais verte.
    """
    if not _enabled() or revision is None:
        return {"enabled": _enabled(), "fresh_seconds": FRESH_SECONDS, "services": []}
    rows, elapsed = await _read_rows(revision)
    return {
        "enabled": True,
        "fresh_seconds": FRESH_SECONDS,
        "batch_age_seconds": int(elapsed) if rows else None,
        # Les détails ne changent jamais l'état ni la fraîcheur : ils l'expliquent.
        "services": [
            {"id": row["id"], "state": row["state"], "age_seconds": row["age"], "stale": row["age"] >= FRESH_SECONDS, **{key: row[key] for key in _DETAIL if key in row}}
            for row in sorted(rows, key=lambda row: row["id"])
        ],
    }


async def operator_relay_payload() -> dict[str, Any]:
    """Clé ``relay`` des sondes OWNER, sur Cloud seulement (le runtime homelab sonde lui-même).

    Liée à la révision du catalogue vérifié ; catalogue absent = aucune donnée.
    """
    if not fastapi_cloud_runtime_detected():
        return {}
    from nabla.api.catalog_routes import fetch_catalog_v2_source

    try:
        revision = (await fetch_catalog_v2_source()).get("catalogRevision")
    except Exception:  # Catalogue indisponible : Relay non lisible, jamais un faux vert.
        revision = None
    return {"relay": await operator_relay_view(revision if isinstance(revision, str) else None)}


async def read_states(revision: str) -> tuple[dict[str, str], float]:
    """Compatibility projection for the anonymous FastAPI service overview."""
    rows, elapsed = await read_observations(revision)
    return {ident: state for ident, (state, _age) in rows.items()}, elapsed


async def _bounded_body(request: Request) -> bytes | JSONResponse:
    body = bytearray()
    try:
        async with asyncio.timeout(3):
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_BODY:
                    return _response(413, "too_large")
                body.extend(chunk)
    except TimeoutError:
        return _response(408, "body_timeout")
    return bytes(body)


def _accepted_batch(raw: bytes) -> dict[str, Any] | JSONResponse:
    """Authenticated body to a storable batch, or its refusal."""
    try:
        data = validate(json.loads(raw), now=datetime.now(timezone.utc))
    except (ValueError, UnicodeError, RecursionError):
        return _response(400, "invalid_json")
    if data is None:
        return _response(422, "invalid_payload")
    # Same rule as the producer, for a TrueNAS image that predates it: keep the
    # previous batch, which ages honestly, and let the slot retry.
    if all(row["state"] == "inactive" for row in data["services"]):
        return _response(422, "no_active_evidence")
    return data


def register_routes(app: FastAPI) -> None:
    @app.post(PATH, include_in_schema=False)
    async def receive(request: Request) -> JSONResponse:
        if not _enabled() or not _secret() or not fastapi_cloud_runtime_detected(request.url.hostname):
            return _response(404, "disabled")
        signatures = request.headers.getlist(HEADER)
        if len(signatures) != 1 or not _SIGNATURE.fullmatch(signatures[0]):
            return _response(401, "signature_required")
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            return _response(415, "json_required")
        raw = await _bounded_body(request)
        if isinstance(raw, JSONResponse):
            return raw
        if not hmac.compare_digest(sign(raw, _secret()), signatures[0]):
            return _response(401, "bad_signature")
        data = _accepted_batch(raw)
        if isinstance(data, JSONResponse):
            return data
        if not await _save(data):
            return _response(409, "stale_or_storage_unavailable")
        from nabla.utils.logger import logger

        logger.info("public_status_relay_accepted", rows=len(data["services"]))
        return _response(202, "accepted")


def enabled_producer() -> bool:
    url = str(getattr(get_settings(), "truenas_federation_cloud_url", "") or "").rstrip("/")
    return _enabled() and bool(_secret()) and homelab_runtime_detected() and url == "https://fastapi-sample.fastapicloud.dev"


def public_view_rows(view: dict[str, Any], catalog: Any) -> list[dict[str, Any]]:
    """Verdicts of TrueNAS's own anonymous ``/api/ui/services``, keyed by entity name.

    That view is already public on TrueNAS (names and summarized states), so
    relaying it adds no exposure. Only a fresh live Backstage v2 board of the
    same catalog revision is relayed; ambiguous titles and UNKNOWN are dropped.
    """
    if (
        not isinstance(view, dict)
        or view.get("boardState") != "fresh"
        or view.get("catalogSource") != "backstage-v2"
        or view.get("catalogRevision") != catalog.catalogRevision
        or not isinstance(view.get("services"), list)
    ):
        return []
    entities = [entity for entity in catalog.entities if entity.kind in ("API", "Component", "Resource")]
    titles = Counter(entity.metadata.title or entity.metadata.name for entity in entities)
    names = Counter(entity.metadata.name for entity in entities)
    by_title = {
        entity.metadata.title or entity.metadata.name: entity.metadata.name
        for entity in entities
        if titles[entity.metadata.title or entity.metadata.name] == 1 and names[entity.metadata.name] == 1
    }
    rows: dict[str, dict[str, Any]] = {}
    for service in view["services"]:
        name = by_title.get(service.get("name")) if isinstance(service, dict) else None
        state = service.get("state") if isinstance(service, dict) else None
        if name and len(name) <= 128 and _REF.fullmatch(name) and state in _STATES and state != "unknown":
            # A fresh board is younger than its own TTL; the Cloud ages it from observed_at.
            rows[name] = {"id": name, "state": state, "age": 0}
    return sorted(rows.values(), key=lambda row: row["id"])[:MAX_ROWS]


def row_detail(source: object) -> dict[str, Any]:
    """Project one TrueNAS board row onto the detail allowlist; anything else is dropped."""
    if not isinstance(source, dict):
        return {}
    latency = source.get("latency_ms")
    runtime = source.get("runtime_primary_container_state") or source.get("runtime_state")
    raw = {
        "http": source.get("http_status"),
        "ms": round(latency) if isinstance(latency, (int, float)) and not isinstance(latency, bool) and math.isfinite(latency) else None,
        "tls": source.get("tls_trusted"),
        "direct": source.get("direct_state"),
        "lan": source.get("internal_state"),
        "runtime": runtime.upper() if isinstance(runtime, str) else None,
        "lifecycle": source.get("lifecycle"),
        "schedule": source.get("schedule"),
        "exposure": source.get("exposure_intent"),
    }
    return {key: value for key, value in raw.items() if value is not None and _DETAIL[key](value)}


def with_details(rows: list[dict[str, Any]], catalog: Any, board: object) -> list[dict[str, Any]]:
    """Attach each relayed entity's board-row details, joined like the v2 projection."""
    entities = [entity for entity in catalog.entities if entity.kind in ("API", "Component", "Resource")]
    homelab = board.get("homelab") if isinstance(board, dict) else None
    board_rows = homelab.get("services") if isinstance(homelab, dict) else None
    by_id = {row["id"]: row for row in board_rows if isinstance(row, dict) and isinstance(row.get("id"), str)} if isinstance(board_rows, list) else {}
    row_ids = entity_row_ids(entities, board)
    ref_by_name = {entity.metadata.name: entity.entityRef for entity in entities}
    return [{**row, **row_detail(by_id.get(row_ids.get(ref_by_name.get(row["id"], ""), "")))} for row in rows]


def _encode(revision: str, rows: list[dict[str, Any]], images: list[dict[str, Any]] | None = None) -> bytes:
    """Signed body; details and images are dropped before any row when the body would exceed MAX_BODY."""
    raw = json.dumps(build_payload(revision, rows, now=datetime.now(timezone.utc), images=images), separators=(",", ":"), sort_keys=True).encode()
    if len(raw) <= MAX_BODY:
        return raw
    bare = [{key: row[key] for key in _ROW_KEYS} for row in rows]
    return json.dumps(build_payload(revision, bare, now=datetime.now(timezone.utc)), separators=(",", ":"), sort_keys=True).encode()


async def observed_image_rows(revision: str) -> list[dict[str, Any]]:
    """Producteur : images du runtime TrueNAS frais, liées à la révision relayée.

    Toute erreur ou incohérence donne une liste vide : les états relayés partent quand même.
    """
    from nabla.api.homelab_runtime import fetch_truenas_runtime
    from nabla.api.service_version_drift import observed_images
    from nabla.api.site_architecture_catalog import fetch_catalog_v2_source

    try:
        source, runtime = await asyncio.wait_for(asyncio.gather(fetch_catalog_v2_source(), fetch_truenas_runtime()), timeout=20.0)
        observed = datetime.fromisoformat(runtime.observed_at.replace("Z", "+00:00"))
    except Exception:  # Images facultatives : jamais un échec du créneau.
        return []
    age = math.ceil((datetime.now(timezone.utc) - observed).total_seconds()) if observed.tzinfo else -1
    if source.get("catalogRevision") != revision or not 0 <= age < TTL:
        return []
    rows = [{"ref": ref, "image": image, "age": age} for ref, image in observed_images(source, runtime).items() if _ENTITY_REF.fullmatch(ref) and relay_image_ok(image)]
    return sorted(rows, key=lambda row: str(row["ref"]))[:MAX_ROWS]


def send_due(now: float) -> bool:
    """Spaced by _MIN_GAP and capped per rolling day, whatever triggers the send."""
    while _sent_at and now - _sent_at[0] >= 86400:
        _sent_at.popleft()
    return len(_sent_at) < _DAILY_SENDS and not (_sent_at and now - _sent_at[-1] < _MIN_GAP)


def inactive_rows(catalog: Any, board: object, age: int) -> list[dict[str, Any]]:
    """Mirror the public UI's inactive classification, without a second policy.

    The canonical projection excludes retired/deprecated catalog entries even
    when no board row exists, and only excludes planned/disabled services when
    a matching board row explicitly reports not_deployed. Names must remain
    unambiguous; a stale relay cannot hide an active Cloud service.
    """
    if type(age) is not int or not 0 <= age < TTL:
        return []
    entities = [entity for entity in catalog.entities if entity.kind in ("API", "Component", "Resource")]
    names = Counter(entity.metadata.name for entity in entities)
    inactive = inactive_entity_refs(entities, board)

    return sorted(
        (
            {"id": entity.metadata.name, "state": "inactive", "age": age}
            for entity in entities
            if entity.entityRef in inactive and names[entity.metadata.name] == 1 and len(entity.metadata.name) <= 128 and _REF.fullmatch(entity.metadata.name)
        ),
        key=lambda row: row["id"],
    )


async def send(
    rows: list[dict[str, Any]],
    revision: str,
    *,
    images: list[dict[str, Any]] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    """Sign and POST already public rows; this request is what wakes Cloud."""
    if not enabled_producer():
        return "disabled"
    if not rows:
        return "no_evidence"
    if not _REVISION.fullmatch(revision):
        return "catalog_unverified"
    now = time.monotonic()
    if not send_due(now):
        return "budget"
    _sent_at.append(now)
    raw = _encode(revision, rows, images)
    if len(raw) > MAX_BODY:
        return "over_budget"
    headers = {"Content-Type": "application/json", HEADER: sign(raw, _secret())}
    try:
        # Generous timeout: this POST usually meets a Cloud cold start.
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=False, trust_env=False, transport=transport) as client:
            response = await client.post(str(get_settings().truenas_federation_cloud_url).rstrip("/") + PATH, content=raw, headers=headers)
    except httpx.HTTPError:
        return "network_unavailable"
    return "sent" if response.status_code == 202 else f"http_{response.status_code}"


async def _local_public_view(app: Any) -> dict[str, Any] | None:
    """Read this TrueNAS app's own anonymous view in-process: no network, no port."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1", timeout=60.0) as client:
        for _ in range(_VIEW_ATTEMPTS):
            response = await client.get("/api/ui/services")
            view = response.json() if response.status_code == 200 else None
            if isinstance(view, dict) and view.get("boardState") == "fresh":
                return view
            await asyncio.sleep(_VIEW_RETRY_SECONDS)
    return None


async def wake_once(app: Any) -> str:
    """One slot: read the local public view, then relay it to Cloud."""
    from nabla.api.site_architecture_catalog import fetch_site_catalog_v2

    if not enabled_producer():
        return "disabled"
    view = await _local_public_view(app)
    if view is None:
        return "view_not_fresh"
    catalog = await asyncio.wait_for(fetch_site_catalog_v2(), timeout=10.0)
    # Keep the existing public allowlist and relay schedule, but carry the
    # actual probe age from the passive local snapshot when it is available.
    from nabla.api import health_board
    from nabla.api.site_health_v2 import (
        _finite_nonnegative_age,
        project_site_health_v2,
    )

    board = await health_board.peek_public_health_board_snapshot()
    # Missing/non-finite/negative snapshot age is not fresh zero-second evidence.
    # Round up fractional ages to avoid extending the signed relay validity.
    raw_board_age = board.get("age_seconds") if isinstance(board, dict) else None
    checked_board_age = _finite_nonnegative_age(raw_board_age)
    board_age = math.ceil(checked_board_age) if checked_board_age is not None else TTL
    projected = project_site_health_v2(catalog, board)
    age_by_ref = {item.entityRef: item for item in projected.observations}
    ref_by_name = {entity.metadata.name: entity.entityRef for entity in catalog.entities if entity.kind in ("API", "Component", "Resource")}
    # Only aggregate counts cross into logs: never emit entity names or raw evidence.
    candidates = public_view_rows(view, catalog)
    exclusions: Counter[str] = Counter()
    rows = []
    for row in candidates:
        observation = age_by_ref.get(ref_by_name.get(row["id"], ""))
        if observation is None:
            exclusions["unobserved"] += 1
            continue
        if observation.state != row["state"]:
            exclusions["state_mismatch"] += 1
            continue
        age = observation.ageSeconds if observation.ageSeconds is not None else board_age
        if age >= TTL:
            exclusions["expired"] += 1
            continue
        rows.append({**row, "age": age})
    active_rows = len(rows)
    images: list[dict[str, Any]] = []
    if _send_detail():
        rows = with_details(rows, catalog, board)
        images = await observed_image_rows(catalog.catalogRevision)
    if _send_inactive():
        relayed = {row["id"] for row in rows}
        rows.extend(row for row in inactive_rows(catalog, board, board_age) if row["id"] not in relayed)
    # A successful HTTP 202 does not prove complete coverage or Cloud application.
    from nabla.utils.logger import logger

    logger.info(
        "public_status_relay_rows",
        rows=min(len(rows), MAX_ROWS),
        view_rows=len(view.get("services", [])),
        candidates=len(candidates),
        matched=active_rows,
        inactive_added=len(rows) - active_rows,
        filtered_unobserved=exclusions["unobserved"],
        filtered_state_mismatch=exclusions["state_mismatch"],
        filtered_expired=exclusions["expired"],
        truncated=max(0, len(rows) - MAX_ROWS),
    )
    if held := hold_reason(active_rows):
        return held
    return await send(rows[:MAX_ROWS], catalog.catalogRevision, images=images)


async def run_wake_slots(app: Any) -> None:
    """TrueNAS clock: relay the local public view at each slot, retrying once.

    Gatus only probes ``/health``, which never refreshes the board, and Cloud
    has no timer: without this loop nothing would reach Cloud.
    """
    from nabla.utils.logger import logger

    while True:
        now = datetime.now(timezone.utc)
        await asyncio.sleep((next_wake(now) - now).total_seconds())
        for attempt in (1, 2):
            try:
                result = await wake_once(app)
            except Exception as exc:
                result = f"error_{type(exc).__name__}"
            logger.info("public_status_relay_wake", result=result, attempt=attempt)
            if result == "sent":
                # Reverse WAN read shares the existing authorized wake window.
                # It never creates a second scheduler or retries a Cloud wake.
                from nabla.api.cloud_external_status_consumer import pull_once

                try:
                    wan_result = await pull_once()
                except Exception as exc:
                    wan_result = f"error_{type(exc).__name__}"
                if wan_result != "disabled":
                    logger.info("cloud_external_status_relay_pull", result=wan_result)
                break
            await asyncio.sleep(_MIN_GAP)
