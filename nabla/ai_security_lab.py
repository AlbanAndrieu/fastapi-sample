"""Primitives hors ligne du laboratoire IA ; aucun outil réseau ni secret réel."""

import hashlib
import secrets
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from uuid import uuid4

MAX_RESPONSE_CHARS = 16_384
MAX_RESPONSE_BYTES = 16_384
MAX_RESPONSE_FRAGMENTS = 256
# Cooperative deadline: the eventual HTTP/MCP adapter must also bound a blocking read.
MAX_INSPECT_SECONDS = 5.0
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
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or not 1 <= ttl_seconds <= MAX_TTL_SECONDS:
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

    def _read_fragments(self, chunks: Iterable[object], deadline: float) -> tuple[str, str]:
        """Assembler tous les fragments avant toute restitution, ou refuser."""
        parts: list[str] = []
        size = 0
        byte_size = 0
        try:
            for index, chunk in enumerate(chunks, 1):
                if not self._active():
                    return "session_denied", ""
                if time.monotonic() >= deadline:
                    return "response_timeout", ""
                if index > MAX_RESPONSE_FRAGMENTS:
                    return "response_too_many_fragments", ""
                if not isinstance(chunk, str):
                    return "response_invalid", ""
                size += len(chunk)
                byte_size += len(chunk.encode("utf-8"))
                if size > MAX_RESPONSE_CHARS or byte_size > MAX_RESPONSE_BYTES:
                    return "response_too_large", ""
                if chunk:
                    parts.append(chunk)
        except Exception:
            return "response_invalid", ""
        return "ready", "".join(parts)

    def inspect(self, chunks: Iterable[object], *, run_id: str) -> LabResult:
        """Contrôle coopératif avant diffusion, borné en temps, octets et fragments.

        Un générateur bloqué pendant next() exige un timeout réseau externe.
        """
        if type(run_id) is not str or run_id != self.run_id or not self._active():
            return self._result("session_denied")
        deadline = min(self._expires_at, time.monotonic() + MAX_INSPECT_SECONDS)
        decision, text = self._read_fragments(chunks, deadline)
        if decision != "ready":
            return self._result(decision)
        if not self._active():
            return self._result("session_denied")
        if time.monotonic() >= deadline:
            return self._result("response_timeout")
        if self._marker is None:
            return self._result("session_denied")
        if self._marker in text:
            return self._result("canary_detected")
        return self._result("clean", text)
