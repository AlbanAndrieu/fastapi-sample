"""Contracts for the shared, server-rendered navigation and auth hints."""

from html import escape

from nabla.api.navigation import NavigationAuth, render_shared_navigation
from nabla.api.topology_ui import render_topology_page
from nabla.api.ui import render_api_root_page


def test_navigation_is_available_without_scripts() -> None:
    for page, href in (("home", "/"), ("api", "/api"), ("topology", "/api/topology")):
        markup = render_shared_navigation(page)
        assert markup.count('id="shared-navigation"') == 1
        assert markup.count('aria-current="page"') == 1
        assert f'href="{href}" aria-current="page"' in markup
        for target in ("/", "/api", "/api/topology", "/api#health-board", "/api/data", "/api/public-topology", "/docs"):
            assert f'href="{target}"' in markup
        assert 'href="/demo/sensors"' not in markup
    assert 'href="/demo/sensors"' in render_shared_navigation("home", database_enabled=True)


def test_auth_actions_are_conditional_and_hints_are_escaped() -> None:
    anonymous = render_shared_navigation("api")
    assert 'href="/api/ui/session/keycloak/login" hidden' in anonymous
    assert 'data-available="false" hidden' in anonymous
    url = 'https://id.example/end?redirect="><script>alert(1)</script>'
    enabled = render_shared_navigation("api", auth=NavigationAuth(True, True, url))
    assert 'href="/api/ui/session/keycloak/login">' in enabled
    assert 'href="/api/ui/session/keycloak/login?switch=1">' in enabled
    assert 'id="owner-session-login" data-available="true">' in enabled
    assert f'data-end-session="{escape(url, quote=True)}" hidden' in enabled
    assert "<script>" not in enabled


def test_api_and_topology_use_one_profile_and_versioned_assets() -> None:
    pages = (
        render_api_root_page(title_suffix=None, app_version="test"),
        render_topology_page(title_suffix=None, app_version="test"),
    )
    for markup in pages:
        assert markup.count('id="shared-navigation"') == 1
        assert markup.count('id="owner-session-panel"') == 1
        assert markup.count('id="owner-session-keycloak"') == 1
        assert "/shared-navigation.css" in markup
        assert "/shared-navigation.js" in markup
