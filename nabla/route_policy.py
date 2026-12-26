"""Authoritative privacy classification for HTTP routes and inventory."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Visibility(StrEnum):
    PUBLIC_CANDIDATE = "PUBLIC_CANDIDATE"
    OWNER = "OWNER"
    SERVICE = "SERVICE"
    INTERNAL = "INTERNAL"
    REVIEW = "REVIEW"


class Credential(StrEnum):
    NONE = "none"
    ADMIN_KEY = "admin_key"
    DIAGNOSTICS_KEY = "diagnostics_key"
    METRICS_KEY = "metrics_key"
    MCP_KEY = "mcp_key"
    ACCESS_JWT = "access_jwt"
    GITHUB_WEBHOOK = "github_webhook"
    FEDERATION_HMAC = "federation_hmac"
    WAN_RELAY_READ = "wan_relay_read"


@dataclass(frozen=True, slots=True)
class RoutePolicy:
    """Desired disclosure and authorization requirements."""

    visibility: Visibility
    credential: Credential = Credential.NONE


PUBLIC = RoutePolicy(Visibility.PUBLIC_CANDIDATE)
REVIEW = RoutePolicy(Visibility.REVIEW)
DIAGNOSTIC = RoutePolicy(Visibility.OWNER, Credential.DIAGNOSTICS_KEY)
SITE_CATALOG = RoutePolicy(Visibility.SERVICE, Credential.DIAGNOSTICS_KEY)
OWNER = RoutePolicy(Visibility.OWNER, Credential.ACCESS_JWT)
ADMIN = RoutePolicy(Visibility.INTERNAL, Credential.ADMIN_KEY)
INTERNAL = RoutePolicy(Visibility.INTERNAL, Credential.DIAGNOSTICS_KEY)
METRICS = RoutePolicy(Visibility.INTERNAL, Credential.METRICS_KEY)
MCP = RoutePolicy(Visibility.INTERNAL, Credential.MCP_KEY)
WEBSOCKET = RoutePolicy(Visibility.INTERNAL, Credential.ACCESS_JWT)

# /api/audit/snapshot : le handler ne sert que les lectures LAN directes (nabla/api/audit_snapshot.py).
_PUBLIC = frozenset(
    {
        "/health",
        "/livez",
        "/api/public-homelab/v1",
        "/api/ui/services",
        "/api/site/rss/v1",
        "/api/audit/snapshot",
        # Coquilles HTML : leurs données passent par des routes protégées.
        "/",
        "/api",
        "/api/topology",
        # Version seule : lue sans clé par le smoke CI, cron.sh, le smoke Talos et l'alerte de dérive UI.
        "/api/runtime-version",
        "/v2/version",
        # Pings statiques et données d'exemple figées.
        "/ping",
        "/v1/ping",
        "/v1/pong",
        "/v2/ping",
        "/api/data",
        "/favicon.ico",
        # Flux SSE de rechargement, enregistré seulement en mode debug.
        "/hot-reload",
    },
)
# Ressources statiques de l'UI (JS/CSS) et éléments d'exemple figés.
_PUBLIC_READ_PREFIXES = ("/api/assets", "/api/items")
_DIAGNOSTIC_EXACT = frozenset(
    {
        "/api/homelab-services",  # Retired route: keep denial if accidentally re-registered.
        "/api/homelab-topology",
        "/api/public-topology",
        "/api/runtime/topology",
        "/healthz",
        "/sickz",
        "/readyz",
        "/sentry-debug",
        "/api/home/metrics/history",
        "/api/runtime/resources",
        "/api/topology-telemetry",
        "/api/home/appliance/pulse",
    },
)


def within(path: str, prefix: str) -> bool:
    """Use segment boundaries, not unsafe startswith('/admin')."""
    return path == prefix or path.startswith(prefix + "/")


_READ_METHODS = frozenset({"GET", "HEAD"})
# Evaluated in order; the first matching segment prefix wins.
_PREFIX_POLICIES: tuple[tuple[str, RoutePolicy], ...] = (
    ("/private/ops", OWNER),
    ("/a2a", OWNER),
    ("/admin", ADMIN),
    ("/mcp", MCP),
    # Outbound MCP client operations (tool calls): never REVIEW, which was anonymous before strict mode.
    ("/v1/mcp/ops", MCP),
    # Strix vuln-0001 : recherche web payante (Tavily) ou relais SearXNG, jamais anonyme.
    # Les clients MCP envoient déjà X-Diagnostics-Key.
    ("/v1/tavily", INTERNAL),
    ("/v1/searxng", INTERNAL),
    # Outils MCP (profil, Bababou, tri RSS) : consomment des tokens LLM côté client, jamais anonymes.
    ("/v2/profile/search", INTERNAL),
    ("/v2/bababou/search", INTERNAL),
    ("/v2/rss/triage", INTERNAL),
    # Workflow LangGraph : appels LLM côté serveur (tokens LiteLLM).
    ("/run", INTERNAL),
    ("/metrics", INTERNAL),
    # Démos navigateur (notes en base, capteurs Redis/PostgreSQL, outils MCP de démo) :
    # session SSO du propriétaire ou clé diagnostics, jamais anonymes.
    ("/notes", DIAGNOSTIC),
    ("/demo", DIAGNOSTIC),
    ("/events", DIAGNOSTIC),
    ("/stream", DIAGNOSTIC),
    ("/chart-data", DIAGNOSTIC),
    ("/charts", DIAGNOSTIC),
    ("/sensor-data", DIAGNOSTIC),
    ("/stats", DIAGNOSTIC),
    ("/queue-status", DIAGNOSTIC),
    # Appels sortants (SSRF de démo vers 169.254.169.254, passerelle, httpbin) et
    # tâches qui bloquent la boucle (/io_task dort 1 s) ou s'amplifient (/chain).
    ("/async-data", INTERNAL),
    ("/external-api", INTERNAL),
    ("/internal-cloud-api", INTERNAL),
    ("/gateway", INTERNAL),
    ("/io_task", INTERNAL),
    ("/cpu_task", INTERNAL),
    ("/chain", INTERNAL),
    ("/profile-me", INTERNAL),
    ("/error_test", INTERNAL),
    ("/v1/appwrite", INTERNAL),
    # Comptes de démo fastapi-users et relais Keycloak (mot de passe) : sans consommateur public,
    # l'inscription anonyme écrirait en base et /keycloak/login relaierait du bourrage d'identifiants.
    ("/auth", INTERNAL),
    ("/users", INTERNAL),
    ("/keycloak", INTERNAL),
    # Routes de développement déjà limitées à ENV=dev (require_dev_env) ou au mode debug.
    ("/test", INTERNAL),
    ("/ff", INTERNAL),
    # Journaux et métadonnées d'exécution : loopback en plus (require_loopback), outils MCP avec clé.
    ("/v1/runtime", INTERNAL),
)


# Session owner : publique, chaque handler vérifie origine, réseau et identité.
# Le callback Keycloak (PKCE) vérifie en plus l'état signé et le JWT.
_SESSION_ROUTES = frozenset(
    {("/api/ui/session", m) for m in ("GET", "HEAD", "POST")}
    | {("/api/ui/session/logout", "POST")}
    | {(p, m) for p in ("/api/ui/session/keycloak/login", "/api/ui/session/keycloak/callback") for m in ("GET", "HEAD")},
)


_MACHINE_ROUTES = {
    ("/webhooks/github", "POST"): RoutePolicy(Visibility.SERVICE, Credential.GITHUB_WEBHOOK),
    ("/federation/services", "POST"): RoutePolicy(Visibility.SERVICE, Credential.FEDERATION_HMAC),
    ("/federation/rss", "POST"): RoutePolicy(Visibility.SERVICE, Credential.FEDERATION_HMAC),
    ("/federation/cloud-external-status", "GET"): RoutePolicy(Visibility.SERVICE, Credential.WAN_RELAY_READ),
}


def _http_route_policy(path: str, method: str) -> RoutePolicy:
    machine = _MACHINE_ROUTES.get((path, method))
    if machine is not None:
        return machine
    if path == "/metrics" and method in _READ_METHODS:
        return METRICS
    if (path, method) in _SESSION_ROUTES:
        return PUBLIC
    if path in {"/api/site/catalog/v2", "/api/site/health/v2"} and method in _READ_METHODS:
        return SITE_CATALOG
    for prefix, policy in _PREFIX_POLICIES:
        if within(path, prefix):
            return policy
    if path in _DIAGNOSTIC_EXACT or within(path, "/api/homelab") or within(path, "/api/health-board"):
        return DIAGNOSTIC
    if method in _READ_METHODS and (path in _PUBLIC or any(within(path, p) for p in _PUBLIC_READ_PREFIXES)):
        return PUBLIC
    return REVIEW


def route_policy_for(path: str, *, method: str = "GET", kind: str = "http") -> RoutePolicy:
    """Unknown routes require REVIEW, never implicit public approval."""
    if kind == "websocket":
        return WEBSOCKET if within(path, "/ws") else REVIEW
    if kind != "http":
        # Includes opaque mounts: their inner routes cannot be inventoried.
        return REVIEW
    return _http_route_policy(path, method.upper())
