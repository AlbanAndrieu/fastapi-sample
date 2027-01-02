"""One server-rendered, accessible navigation for the public UI shells."""

from dataclasses import dataclass
from html import escape


@dataclass(frozen=True, slots=True)
class NavigationAuth:
    keycloak_available: bool = False
    fallback_available: bool = False
    end_session_url: str = ""


def render_shared_navigation(
    page: str,
    *,
    database_enabled: bool = False,
    auth: NavigationAuth | None = None,
) -> str:
    """Only fixed local destinations and escaped server-derived configuration."""
    auth = auth or NavigationAuth()
    french = page == "home"
    links = [
        ("home", "/", "Accueil" if french else "Home"),
        ("api", "/api", "Catalogue de services" if french else "Service catalog"),
        ("topology", "/api/topology", "Topologie" if french else "Topology"),
        ("health", "/api#health-board", "Santé" if french else "Health"),
        ("data", "/api/data", "API"),
        ("public-topology", "/api/public-topology", "Topologie JSON" if french else "Public topology JSON"),
        ("docs", "/docs", "Documentation API" if french else "API Docs"),
    ]
    if database_enabled:
        links.append(("demo", "/demo/sensors", "Démo historique" if french else "Historical demo"))
    entries = []
    for name, href, label in links:
        current = ' aria-current="page"' if page == name else ""
        entries.append(f'<a href="{href}"{current}>{label}</a>')
    menu_items = "\n".join(entries)
    login_label = "Connexion" if french else "Sign in"
    profile_label = "Profil" if french else "Profile"
    keycloak_hidden = "" if auth.keycloak_available else " hidden"
    fallback_hidden = "" if auth.fallback_available else " hidden"
    keycloak_allowed = str(auth.keycloak_available).lower()
    fallback_allowed = str(auth.fallback_available).lower()
    initial_state = (
        ("Connectez-vous pour accéder aux diagnostics." if french else "Sign in to access owner diagnostics.")
        if auth.keycloak_available
        else ("Connexion Keycloak indisponible sur cet accès." if french else "Keycloak sign-in unavailable from this access.")
    )
    return f"""<header class="shared-header" id="shared-navigation" data-page="{escape(page)}">
    <div class="shared-nav">
        <details id="shared-menu" class="shared-disclosure">
            <summary aria-controls="shared-menu-panel" class="shared-control">
                <span class="shared-burger" aria-hidden="true"><i></i><i></i><i></i></span>
                <span>Menu</span>
            </summary>
            <nav id="shared-menu-panel" class="shared-popover" aria-label="Navigation">
                {menu_items}
            </nav>
        </details>
        <a href="/" class="shared-brand">FastAPI Sample</a>
        <details id="shared-profile" class="shared-disclosure shared-profile">
            <summary aria-controls="owner-session-panel" class="shared-control">
                <span class="shared-person" aria-hidden="true"></span>
                <span id="owner-profile-label" data-login-label="{login_label}" data-profile-label="{profile_label}">{login_label}</span>
            </summary>
            <div class="shared-popover" id="owner-session-panel" role="group" aria-label="Owner diagnostics access">
                <span id="owner-session-state" role="status">{initial_state}</span>
                <a id="owner-session-keycloak" data-available="{keycloak_allowed}" href="/api/ui/session/keycloak/login"{keycloak_hidden}>{"Se connecter" if french else "Sign in with Keycloak"}</a>
                <a id="owner-session-keycloak-switch" data-available="{keycloak_allowed}" href="/api/ui/session/keycloak/login?switch=1"{keycloak_hidden}>{"Changer de compte" if french else "Use another account"}</a>
                <a id="owner-session-diagnostics" href="/api?operator=1&amp;ui_full=1" hidden>Diagnostics OWNER</a>
                <button type="button" id="owner-session-login" data-available="{fallback_allowed}"{fallback_hidden}>{"Accès de secours" if french else "Fallback access"}</button>
                <button type="button" id="owner-session-logout" data-end-session="{escape(auth.end_session_url, quote=True)}" hidden>End owner session</button>
                <form id="owner-session-form" hidden autocomplete="off">
                    <label for="owner-session-key">Diagnostics access key (not stored)</label>
                    <input id="owner-session-key" type="password" autocomplete="off" spellcheck="false">
                    <button type="submit">Unlock for 20 minutes</button>
                    <button type="button" id="owner-session-cancel">Cancel</button>
                </form>
            </div>
        </details>
    </div>
</header>"""
