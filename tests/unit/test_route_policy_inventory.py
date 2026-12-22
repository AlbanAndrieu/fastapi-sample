"""Toute route HTTP servie a une politique explicite : aucune ne retombe en REVIEW.

L'inventaire part du routage réel (routes cachées de l'OpenAPI comprises),
pas du schéma : Strix vuln-0001 venait d'une route anonyme non classée.
"""

from __future__ import annotations

import pytest
from starlette.routing import Mount

from nabla.route_policy import Credential, Visibility, route_policy_for
from server_app import app

# Montages : le middleware HTTP les classe par leur préfixe (/admin, /a2a), pas comme montage.
_MIN_EXPECTED_ROUTES = 100
# Documentation OpenAPI : REVIEW voulu, ouverte hors mode strict (DAST ZAP), fermée en strict.
_DELIBERATE_REVIEW = frozenset({(m, p) for m in ("GET", "HEAD") for p in ("/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json")})


def _app_route(endpoint) -> bool:
    # D'autres tests ajoutent des routes au singleton de l'application : hors inventaire.
    return not getattr(endpoint, "__module__", "").startswith("tests")


def _served_http_routes(routes) -> set[tuple[str, str]]:
    served: set[tuple[str, str]] = set()
    for route in routes:
        if type(route).__name__ == "_IncludedRouter":
            contexts = route.effective_route_contexts
            for ctx in contexts() if callable(contexts) else contexts:
                if _app_route(ctx.endpoint):
                    served.update((method, ctx.path) for method in ctx.methods or ())
        elif isinstance(route, Mount):
            served.add(("GET", route.path + "/"))
        elif _app_route(getattr(route, "endpoint", None)):
            served.update((method, route.path) for method in getattr(route, "methods", None) or ())
    return served


def test_every_served_http_route_is_classified():
    served = _served_http_routes(app.router.routes)
    # Garde contre un changement interne de FastAPI qui viderait silencieusement l'inventaire.
    assert len(served) >= _MIN_EXPECTED_ROUTES, len(served)
    unclassified = sorted((m, p) for m, p in served if route_policy_for(p, method=m).visibility is Visibility.REVIEW and (m, p) not in _DELIBERATE_REVIEW)
    assert unclassified == []


@pytest.mark.parametrize(
    ("path", "method"),
    [
        ("/notes/", "GET"),
        ("/notes/1/", "DELETE"),
        ("/demo/add", "GET"),
        ("/events", "POST"),
        ("/stream", "GET"),
        ("/internal-cloud-api", "GET"),
        ("/external-api", "GET"),
        ("/gateway/assistant", "GET"),
        ("/io_task", "GET"),
        ("/chain", "GET"),
        ("/auth/register", "POST"),
        ("/users/me", "GET"),
        ("/keycloak/login", "POST"),
        ("/v1/appwrite/health", "GET"),
        ("/test/env", "GET"),
    ],
)
def test_demo_and_outbound_routes_require_a_credential(path, method):
    assert route_policy_for(path, method=method).credential is not Credential.NONE


@pytest.mark.parametrize("path", ["/", "/api", "/v2/version", "/api/runtime-version", "/ping", "/api/assets/home-operations.js"])
def test_shells_versions_and_pings_stay_public(path):
    assert route_policy_for(path, method="GET").visibility is Visibility.PUBLIC_CANDIDATE


def test_public_shells_do_not_accept_anonymous_writes():
    assert route_policy_for("/", method="POST").visibility is Visibility.REVIEW
    assert route_policy_for("/api/items/1", method="POST").visibility is Visibility.REVIEW
