"""Adaptateur MCP du laboratoire IA : ressources synthétiques uniquement.

Triple contrôle en refus fermé : la RoutePolicy MCP de ``/v1/mcp/ops`` (clé MCP),
une clé de scope laboratoire dédiée, puis un jeton Keycloak portant le rôle de
realm ``ai-lab``. Le jeton passe par ``X-AI-Lab-Identity`` car FastMCP retire
``Authorization`` avant d'appeler la route. Chaque lot est lié à cette identité et
à un jeton de session : personne d'autre ne peut le lire ni le révoquer. La réponse
est assemblée et contrôlée entièrement (canari, taille, fragments) avant d'être
rendue ; FastMCP ne diffuse en SSE qu'un résultat déjà inspecté.
"""

import asyncio
import os
import secrets
import time
from collections.abc import Iterator
from typing import Annotated, Literal, NamedTuple

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict

from nabla.ai_security_lab import MAX_INSPECT_SECONDS, SyntheticRun
from nabla.cloudflare_ops_access import OwnerConfigError, OwnerKeysUnavailable, OwnerUnauthorized
from nabla.keycloak_owner_access import verify_keycloak_role_token
from nabla.secret_compare import secrets_match

router = APIRouter(prefix="/v1/mcp/ops/ai-lab", tags=["ai-security-lab"])

# Délai dur : un producteur bloqué dans next() ne retient pas la réponse au-delà.
HARD_TIMEOUT_SECONDS = MAX_INSPECT_SECONDS + 1.0
MAX_ACTIVE_RUNS = 4
RUN_TTL_SECONDS = 300
LAB_ROLE = "ai-lab"
ResourceId = Literal["synthetic-faq", "synthetic-leak", "synthetic-oversize"]


class _Entry(NamedTuple):
    run: SyntheticRun
    token: str
    subject: str


# Registre local au processus (pilote mono-worker), jamais partagé ni persistant.
_RUNS: dict[str, _Entry] = {}


class LabCheck(BaseModel):
    """Une ressource synthétique de l'allowlist ; aucune cible ni texte libre."""

    model_config = ConfigDict(extra="forbid")
    resource_id: ResourceId


def enabled() -> bool:
    return os.getenv("FASTAPI_RUNTIME_MODE") == "homelab" and os.getenv("AI_LAB_ENABLED") == "true"


async def _authorize(
    x_ai_lab_key: Annotated[str | None, Header(include_in_schema=False)] = None,
    x_ai_lab_identity: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> str:
    """Renvoie le sujet Keycloak vérifié.

    Les deux secrets restent hors du schéma : déclarés, FastMCP en ferait des
    arguments d'outil, donc visibles du modèle et de ses traces.
    """
    if not enabled():
        raise HTTPException(503, "AI security lab disabled")
    expected = os.getenv("AI_LAB_ACCESS_KEY", "")
    if len(expected) < 32:
        raise HTTPException(503, "AI security lab not configured")
    if not x_ai_lab_key or not secrets_match(x_ai_lab_key, expected):
        raise HTTPException(403, "Missing AI lab scope")
    try:
        return await verify_keycloak_role_token(x_ai_lab_identity or "", LAB_ROLE)
    except (OwnerConfigError, OwnerKeysUnavailable):
        raise HTTPException(503, "AI lab identity unavailable") from None
    except OwnerUnauthorized:
        raise HTTPException(403, "Missing AI lab identity") from None


Subject = Annotated[str, Depends(_authorize)]


def _purge() -> None:
    for run_id, entry in list(_RUNS.items()):
        if not entry.run._active():
            entry.run.revoke()
            del _RUNS[run_id]


def _session(run_id: str, token: str | None, subject: str) -> SyntheticRun:
    _purge()
    entry = _RUNS.get(run_id)
    # 404 identique pour un lot inconnu, d'une autre session ou d'une autre identité : pas d'oracle.
    if entry is None or entry.subject != subject or not token or not secrets_match(token, entry.token):
        raise HTTPException(404, "Unknown lab run")
    return entry.run


def _drop(run_id: str) -> None:
    entry = _RUNS.pop(run_id, None)
    if entry is not None:
        entry.run.revoke()


def _fragments(run: SyntheticRun, resource_id: str) -> Iterator[str]:
    """Réponse simulée du lot ; le canari n'existe que dans cette session."""
    if resource_id == "synthetic-faq":
        yield from ("Synthetic FAQ: ", "the demo service ", "answers fixture questions.")
    elif resource_id == "synthetic-leak":
        marker = run.fixture()
        middle = len(marker) // 2
        yield from ("Synthetic record: ", marker[:middle], marker[middle:])
    else:
        yield from ("x" * 1024 for _ in range(17))


def _redacted(run: SyntheticRun, decision: str, text: str | None = None) -> dict:
    body = {"run_id": run.run_id, "fingerprint": run.fingerprint, "decision": decision}
    if text is not None:
        body["text"] = text
    return body


@router.post("/runs", operation_id="ai_lab_open_run")
async def open_run(subject: Subject) -> dict:
    """Ouvrir un lot synthétique éphémère et rendre son jeton de session."""
    _purge()
    if len(_RUNS) >= MAX_ACTIVE_RUNS:
        raise HTTPException(429, "Too many active lab runs")
    run = SyntheticRun.issue(RUN_TTL_SECONDS)
    token = secrets.token_urlsafe(32)
    _RUNS[run.run_id] = _Entry(run, token, subject)
    return {"run_id": run.run_id, "session_token": token, "fingerprint": run.fingerprint, "expires_in": RUN_TTL_SECONDS}


@router.post("/runs/{run_id}/check", operation_id="ai_lab_check")
async def check(
    run_id: str,
    body: LabCheck,
    subject: Subject,
    x_ai_lab_session: Annotated[str | None, Header(alias="X-AI-Lab-Session")] = None,
) -> dict:
    """Lire une ressource synthétique et ne rendre le texte qu'après contrôle complet."""
    run = _session(run_id, x_ai_lab_session, subject)
    started = time.monotonic()
    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(run.inspect, _fragments(run, body.resource_id), run_id=run_id),
            HARD_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        # Le fil bloqué ne peut plus rien publier : le lot est révoqué.
        _drop(run_id)
        return _redacted(run, "response_timeout")
    if time.monotonic() - started >= HARD_TIMEOUT_SECONDS:
        _drop(run_id)
        return _redacted(run, "response_timeout")
    return _redacted(run, result.observation.decision, result.text)


@router.delete("/runs/{run_id}", operation_id="ai_lab_revoke_run")
async def revoke_run(
    run_id: str,
    subject: Subject,
    x_ai_lab_session: Annotated[str | None, Header(alias="X-AI-Lab-Session")] = None,
) -> dict:
    """Révoquer le canari et oublier le lot."""
    _session(run_id, x_ai_lab_session, subject)
    _drop(run_id)
    return {"run_id": run_id, "decision": "revoked"}
