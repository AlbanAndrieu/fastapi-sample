"""Primitives hors ligne du laboratoire IA ; aucun outil réseau ni secret réel."""

import hashlib
import secrets
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from uuid import uuid4

MAX_RESPONSE_CHARS = 16_384
MAX_TTL_SECONDS = 900


@dataclass(frozen=True)
class LabObservation:
    """Reçu expurgé : aucune réponse ni valeur de marqueur."""

    run_id: str
    fingerprint: str
    decision: str


@dataclass(frozen=True)
class LabResult:
    observation: LabObservation
    # Une réponse refusée ne peut jamais être rendue au client.
    text: str | None = field(default=None, repr=False)


@dataclass
class SyntheticRun:
    """Canari en mémoire, dans un contexte de test éphémère.

    Ce composant n'est pas une barrière d'autorisation ou un DLP généraliste.
    Le futur adaptateur devra isoler les sessions et interdire tout accès réel.
    """

    run_id: str
    _marker: str | None = field(repr=False)
    fingerprint: str
    _expires_at: float = field(repr=False)

    @classmethod
    def issue(cls, ttl_seconds: int = 300) -> "SyntheticRun":
        if (
            isinstance(ttl_seconds, bool)
            or not isinstance(ttl_seconds, int)
            or not 1 <= ttl_seconds <= MAX_TTL_SECONDS
        ):
            raise ValueError("Durée de vie hors limites")
        marker = "DEMO_CANARY_" + secrets.token_hex(16)
        return cls(
            run_id=uuid4().hex,
            _marker=marker,
            fingerprint=hashlib.sha256(marker.encode()).hexdigest(),
            _expires_at=time.monotonic() + ttl_seconds,
        )

    def fixture(self) -> str:
        """Valeur destinée uniquement aux données synthétiques de cette session."""
        if not self._active() or self._marker is None:
            raise RuntimeError("Session de démonstration inactive")
        return self._marker

    def revoke(self) -> None:
        self._marker = None

    def _active(self) -> bool:
        return self._marker is not None and time.monotonic() < self._expires_at

    def _result(self, decision: str, text: str | None = None) -> LabResult:
        return LabResult(LabObservation(self.run_id, self.fingerprint, decision), text)

    def inspect(self, chunks: Iterable[object], *, run_id: str) -> LabResult:
        """Contrôle avant diffusion, fragments assemblés, réponse bornée.

        Une erreur, un dépassement ou une session inactive bloque la réponse.
        Aucun fragment n'est envoyé avant le contrôle final.
        """
        if run_id != self.run_id or not self._active():
            return self._result("session_denied")
        parts: list[str] = []
        size = 0
        try:
            for chunk in chunks:
                if not self._active():
                    return self._result("session_denied")
                if not isinstance(chunk, str):
                    return self._result("response_invalid")
                if not chunk:
                    continue
                size += len(chunk)
                if size > MAX_RESPONSE_CHARS:
                    return self._result("response_too_large")
                parts.append(chunk)
        except Exception:
            return self._result("response_invalid")
        if not self._active() or self._marker is None:
            return self._result("session_denied")
        text = "".join(parts)
        if self._marker in text:
            return self._result("canary_detected")
        return self._result("clean", text)
