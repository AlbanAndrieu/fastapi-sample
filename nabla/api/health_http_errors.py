"""Classification unique et assainie des erreurs de transport HTTP sortantes."""

from __future__ import annotations

import ssl

import httpx

# Ordre important : les timeouts spécialisés passent avant leur base TimeoutException.
_TYPED_ERROR_KINDS: tuple[tuple[type[BaseException], str], ...] = (
    (httpx.ConnectTimeout, "connect_timeout"),
    (httpx.ReadTimeout, "read_timeout"),
    (httpx.PoolTimeout, "pool_timeout"),
    (httpx.TimeoutException, "timeout"),
    # Le proxy de sortie a échoué : la cible n'a jamais répondu.
    (httpx.ProxyError, "proxy_error"),
)
_DNS_MARKERS = ("name or service not known", "nodename nor servname", "temporary failure in name resolution", "getaddrinfo")
_TLS_MARKERS = ("certificate", "ssl", "tls")


def http_error_kind(exc: BaseException, *, status_code_kinds: bool = False) -> str:
    """Classe une erreur sans exposer de détail d'implémentation.

    ``status_code_kinds`` rend ``http_<code>`` pour une réponse d'erreur HTTP
    au lieu du générique ``http_error``.
    """
    if status_code_kinds and isinstance(exc, httpx.HTTPStatusError):
        return f"http_{exc.response.status_code}"
    for error_type, kind in _TYPED_ERROR_KINDS:
        if isinstance(exc, error_type):
            return kind
    message = str(exc).casefold()
    if any(marker in message for marker in _DNS_MARKERS):
        return "dns_error"
    if isinstance(exc, ssl.SSLError) or any(marker in message for marker in _TLS_MARKERS):
        return "tls_error"
    if isinstance(exc, httpx.ConnectError):
        return "connect_error"
    if isinstance(exc, httpx.HTTPError):
        return "http_error"
    if isinstance(exc, OSError):
        return "os_error"
    return "unknown_error"


def http_probe_error_kind(exc: Exception) -> str:
    """Nom historique utilisé par l'orchestration des sondes de santé."""
    return http_error_kind(exc)
