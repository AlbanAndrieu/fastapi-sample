"""Regression tests for the external API landing-page assets."""

from importlib import import_module
from pathlib import Path
import re
from struct import unpack

from fastapi import FastAPI
from fastapi.testclient import TestClient

from nabla.api.ui_assets import ASSETS_PATH, ASSETS_REVISION, VERSIONED_PATH, asset_url, assets_revision
from nabla.routes import register_routes


_ASSET_DIR = Path(__file__).parents[2] / "nabla" / "api" / "assets"


def test_api_page_serves_external_assets() -> None:
    app = FastAPI(version="test-version")
    register_routes(app)
    client = TestClient(app)

    page = client.get("/api")
    entry = client.get("/api/assets/api-health-entry.js")
    bootstrap = client.get("/api/assets/api-health.js")
    controller = client.get("/api/assets/api-health-controller.js")
    health = client.get("/api/assets/api-health-core.js")
    board = client.get("/api/assets/api-health-board.js")
    dependency = client.get("/api/assets/api-health-dependency.js")
    ui = client.get("/api/assets/api-health-ui.js")
    sickz = client.get("/api/assets/api-sickz.js")
    sickz_policy = client.get("/api/assets/api-sickz-policy.js")
    sickz_ports = client.get("/api/assets/api-sickz-port-labels.js")
    styles = client.get("/api/assets/api.css")
    base_styles = client.get("/api/assets/api-base.css")
    health_styles = client.get("/api/assets/api-health.css")
    sickz_styles = client.get("/api/assets/api-sickz.css")
    mobile_styles = client.get("/api/assets/api-mobile.css")
    open_graph = client.get("/api/assets/open-graph.png")

    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store, max-age=0"
    assert page.headers["pragma"] == "no-cache"
    assert f'href="{asset_url("api.css")}"' in page.text
    assert f'type="module" src="{asset_url("api-health-entry.js")}"' in page.text
    assert "function computeOverall" not in page.text
    assert 'property="og:type" content="website"' in page.text
    assert 'property="og:image" content="https://fastapi-sample.fastapicloud.dev/api/assets/open-graph.png"' in page.text
    assert 'name="twitter:card" content="summary_large_image"' in page.text

    assert open_graph.status_code == 200
    assert open_graph.headers["content-type"] == "image/png"
    assert unpack(">II", open_graph.content[16:24]) == (1200, 630)

    for asset in (
        entry,
        bootstrap,
        controller,
        board,
        health,
        dependency,
        ui,
        sickz,
        sickz_policy,
        sickz_ports,
    ):
        assert asset.status_code == 200
        assert "javascript" in asset.headers["content-type"]
        assert asset.headers["cache-control"] == "no-store, max-age=0"
        assert asset.headers["pragma"] == "no-cache"

    assert 'from "./api-public-services.js"' in entry.text
    assert 'import("./api-health.js")' in entry.text
    assert 'from "./api-health-controller.js"' in bootstrap.text
    assert 'from "./api-sickz-port-labels.js"' in bootstrap.text
    assert 'from "./api-health-core.js"' in controller.text
    assert 'from "./api-health-board.js"' in controller.text
    assert 'from "./api-sickz.js"' in controller.text
    assert 'from "./api-health-dependency.js"' in health.text
    assert 'from "./api-health-ui.js"' in health.text
    assert 'from "./api-health-ui.js"' in sickz.text
    assert 'from "./api-sickz-policy.js"' in sickz.text
    assert 'from "./api-health-ui.js"' in sickz_policy.text
    assert 'from "./api-health-core.js"' not in sickz.text
    assert "function computeOverall" in health.text
    assert "function computeOverall" in sickz.text
    assert '10443: "pfSense"' in sickz_ports.text
    assert '3000: "ntopng"' in sickz_ports.text
    assert '4000: "LiteLLM"' in sickz_ports.text
    assert '8200: "Vault"' in sickz_ports.text

    for asset in (styles, base_styles, health_styles, sickz_styles, mobile_styles):
        assert asset.status_code == 200
        assert "text/css" in asset.headers["content-type"]
        assert asset.headers["cache-control"] == "no-store, max-age=0"

    assert '@import url("./api-base.css")' in styles.text
    assert '@import url("./api-health.css")' in styles.text
    assert '@import url("./api-sickz.css")' in styles.text
    assert '@import url("./api-mobile.css")' in styles.text
    assert "body {" in base_styles.text
    assert ".health-board" in health_styles.text
    assert ".sickz-pfsense-port" in sickz_styles.text
    assert "@media (max-width: 768px)" in mobile_styles.text
    assert ".service-filter-control" in mobile_styles.text
    assert ".runtime-topology-grid" in mobile_styles.text
    assert ".truenas-pipeline" in mobile_styles.text


def test_health_board_platform_order_is_asset_contract() -> None:
    script = (_ASSET_DIR / "api-health-core.js").read_text(encoding="utf-8")

    priority_start = script.index("const first = [")
    priority_end = script.index("];", priority_start)
    priority = script[priority_start:priority_end]
    order = [
        priority.index('"albandrieu_truenas"'),
        priority.index('"cloudflare"'),
        priority.index('"pfsense"'),
        priority.index('"litellm"'),
        priority.index('"sentry"'),
        priority.index('"logfire"'),
    ]
    assert order == sorted(order)

    mandatory_start = script.index("export const MANDATORY = new Set([")
    mandatory_end = script.index("]);", mandatory_start)
    mandatory = script[mandatory_start:mandatory_end]
    assert '"albandrieu_truenas"' in mandatory
    assert '"cloudflare"' not in mandatory
    assert '"pfsense"' not in mandatory
    assert '"logfire"' not in mandatory


def test_platform_labels_are_owned_by_health_module() -> None:
    script = (_ASSET_DIR / "api-health-core.js").read_text(encoding="utf-8")

    assert 'cloudflare: "Cloudflare Tunnels"' in script
    assert 'pfsense: "pfSense API"' in script
    assert 'albandrieu_truenas: "TrueNAS HTTPS"' in script
    assert 'truenas_api: "TrueNAS API"' in script
    assert 'logfire: "Pydantic Logfire"' in script


def test_health_detail_identifies_talos_vm_runtime_evidence() -> None:
    script = (_ASSET_DIR / "api-health-detail.js").read_text(encoding="utf-8")

    assert 'key === "talos" && check.probe === "truenas_vm_query"' in script
    assert "stopped (standby)" in script
    assert "control plane ${upRequired}/${required.length} running" in script
    assert "evidence: vm.query" in script


def test_refresh_event_is_logged_and_health_responses_are_not_cached() -> None:
    app = FastAPI(version="test-version")
    register_routes(app)
    client = TestClient(app)

    refresh = client.post(
        "/api/health-board/refresh-event",
        headers={"Referer": "https://example.test/api#health-board"},
    )

    assert refresh.status_code == 204
    assert refresh.headers["cache-control"] == "no-store, max-age=0"

    controller = (_ASSET_DIR / "api-health-controller.js").read_text(encoding="utf-8")
    board = (_ASSET_DIR / "api-health-board.js").read_text(encoding="utf-8")
    assert 'fetch("/api/health-board/refresh-event"' in controller
    assert 'cache: "no-store"' in controller
    assert 'cache: "no-store"' in board
    assert 'fetch("/api/health-board/cache/reset"' in controller
    assert '"X-Diagnostics-Key"' not in controller
    assert "window.prompt" not in controller
    assert 'fetch("/api/ui/session"' in (_ASSET_DIR / "api-owner-session.js").read_text(
        encoding="utf-8",
    )
    assert "health-cache-reset" in client.get("/api").text


def test_health_board_explains_dependency_propagation() -> None:
    health = (_ASSET_DIR / "api-health-core.js").read_text(encoding="utf-8")
    dependency = (_ASSET_DIR / "api-health-dependency.js").read_text(encoding="utf-8")

    enrichment = "snapshot.homelab"
    assert 'from "./api-health-board.js"' in health
    assert enrichment in health
    assert 'fetchJson("/api/homelab/health"' not in health
    merged_render = "serviceInventory.reconcile(visible, snapshot),"
    assert "const merged = homelab ? mergeHomelabEvidence(data, homelab) : data;" in health
    assert "includeObservedGarageChecks(merged, homelab, snapshot.state)" in health
    assert merged_render in health
    assert "render(data, snapshot.platform_metrics);" not in health
    assert health.index(enrichment) < health.index(merged_render)
    assert "const dependencyClass = dependencyHealthClass(check);" in health
    assert 'parts.push("RUNNING but degraded")' in dependency
    assert 'parts.push(`blocked by ${blocked.join(", ")}`)' in dependency
    assert 'parts.push(`evidence: ${sources.join(" + ")}`)' in dependency
    assert "check.observation_stale === true" in dependency
    assert "`stale evidence (${Math.round(age)}s old)`" in dependency
    assert 'parts.push(`dependency cycle: ${cycle.join(" ↔ ")}`)' in dependency
    assert '"local_state"' in dependency
    assert '"effective_state"' in dependency
    assert "indexes.byHost.get(host)" in dependency
    assert "indexes.byName.has(name)" in dependency


def test_sickz_tls_unknown_state_is_neutral() -> None:
    script = (_ASSET_DIR / "api-health-ui.js").read_text(encoding="utf-8")
    lock_start = script.index("export function lockHtml")
    lock_end = script.index("export function tunnelHref", lock_start)
    lock = script[lock_start:lock_end]

    assert "else if (tlsTrusted === false)" in lock
    assert 'wrapCls = "sickz-lock--untrusted";' in lock
    assert 'wrapCls = "sickz-lock--unknown";' in lock
    assert "target unreachable or check incomplete" in lock


def test_health_assets_stay_within_refactoring_thresholds() -> None:
    bootstrap = (_ASSET_DIR / "api-health.js").read_text(encoding="utf-8")
    health = (_ASSET_DIR / "api-health-core.js").read_text(encoding="utf-8")
    dependency = (_ASSET_DIR / "api-health-dependency.js").read_text(encoding="utf-8")
    ui = (_ASSET_DIR / "api-health-ui.js").read_text(encoding="utf-8")
    sickz = (_ASSET_DIR / "api-sickz.js").read_text(encoding="utf-8")
    sickz_policy = (_ASSET_DIR / "api-sickz-policy.js").read_text(encoding="utf-8")
    sickz_row_state = (_ASSET_DIR / "api-sickz-row-state.js").read_text(encoding="utf-8")
    sickz_signature = (_ASSET_DIR / "api-sickz-signature.js").read_text(encoding="utf-8")
    sickz_ports = (_ASSET_DIR / "api-sickz-port-labels.js").read_text(encoding="utf-8")

    assert len(bootstrap.splitlines()) < 100  # explicit anonymous/OWNER separation
    assert len(health.splitlines()) < 400
    assert len(dependency.splitlines()) < 250
    assert len(ui.splitlines()) < 250
    assert len(sickz.splitlines()) < 400
    assert len(sickz_policy.splitlines()) < 100
    assert len(sickz_row_state.splitlines()) < 150
    assert len(sickz_signature.splitlines()) < 100
    assert len(sickz_ports.splitlines()) < 150
    assert "installHealthBoardController" in bootstrap
    assert "computeOverall" not in bootstrap


def test_api_style_assets_stay_below_review_threshold() -> None:
    entrypoint = (_ASSET_DIR / "api.css").read_text(encoding="utf-8")
    base = (_ASSET_DIR / "api-base.css").read_text(encoding="utf-8")
    health = (_ASSET_DIR / "api-health.css").read_text(encoding="utf-8")
    sickz = (_ASSET_DIR / "api-sickz.css").read_text(encoding="utf-8")
    mobile = (_ASSET_DIR / "api-mobile.css").read_text(encoding="utf-8")

    assert len(entrypoint.splitlines()) < 20
    assert len(base.splitlines()) < 400
    assert len(health.splitlines()) < 400
    assert len(sickz.splitlines()) < 250
    assert len(mobile.splitlines()) < 400


def test_truenas_ui_explains_timeout_and_source_allowlist() -> None:
    script = (_ASSET_DIR / "api-truenas.js").read_text(encoding="utf-8")

    assert "homelab diagnostics timeout" in script
    assert "source IP blocked by TrueNAS allowlist" in script
    assert "System → Advanced Settings → Allowed IP Addresses" in script
    assert "diagnosticsUnavailable(data, truenas)" in script


def test_optional_runtime_clients_are_installed() -> None:
    assert import_module("cloudflare").Cloudflare is not None
    assert import_module("truenas_api_client").Client is not None


def test_sickz_surfaces_default_deny_and_catalog_icons() -> None:
    health_ui = (_ASSET_DIR / "api-health-ui.js").read_text(encoding="utf-8")
    sickz = (_ASSET_DIR / "api-sickz.js").read_text(encoding="utf-8")
    css = (_ASSET_DIR / "api-sickz.css").read_text(encoding="utf-8")

    assert "selfhstFilenameFromCatalogPath" in health_ui
    assert r"assets\/selfh-icons\/" in health_ui
    assert "SELFHST_ICON_CDN" in health_ui
    assert "cloudflarePolicyWarningHtml" in health_ui
    assert "cloudflare_default_deny" in health_ui
    assert "Cloudflare Default-Deny" in sickz
    assert "cloudflare_access_policy_count" in sickz
    assert "cloudflare_service_auth_attempted" in sickz
    assert "Service token Access OK" in sickz
    assert "cloudflare-policy-warning" in css


def test_health_ui_does_not_render_explicit_direct_failure_as_green() -> None:
    dependency = (_ASSET_DIR / "api-health-dependency.js").read_text(encoding="utf-8")
    groups = (_ASSET_DIR / "api-service-groups.js").read_text(encoding="utf-8")
    sickz_row_state = (_ASSET_DIR / "api-sickz-row-state.js").read_text(encoding="utf-8")

    assert 'check.direct_state === "fail" && check.effective_state === "ok"' in dependency
    assert 'localState === "ok" && directState === "fail"' in groups
    assert 'return row.dataset.semanticStatus === "operational";' in groups
    assert "Policy compliant private exposure" in sickz_row_state


def test_truenas_diagnostics_timeout_preserves_confirmed_https_liveness() -> None:
    script = (_ASSET_DIR / "api-truenas.js").read_text(encoding="utf-8")

    assert "const httpsUp = truenas?.public?.reachable === true;" in script
    assert '"diagnostics timeout · HTTPS up"' in script
    assert '"warn" : "fail"' in script
    assert "Appliance liveness remains confirmed" in script


def test_truenas_ui_distinguishes_raw_tls_warning_from_api_health() -> None:
    script = (_ASSET_DIR / "api-truenas.js").read_text(encoding="utf-8")

    assert "WAN pfSense/HAProxy" in script
    assert "direct LAN" in script
    assert "diagnostics?.connect_target" in script
    assert "raw TLS evidence conflict" in script


def test_truenas_exposure_policy_is_labeled_separately_from_health() -> None:
    script = (_ASSET_DIR / "api-sickz-row-state.js").read_text(encoding="utf-8")

    assert "Direct exposure policy only" in script
    assert "separately from TrueNAS appliance health" in script


def test_truenas_ui_separates_appliance_and_wan_ingress_verdicts() -> None:
    script = (_ASSET_DIR / "api-truenas.js").read_text(encoding="utf-8")

    assert "truenas?.appliance_state" in script
    assert "truenas?.public_ingress_state" in script
    assert "WAN ingress" in script
    assert "TCP connected, but no TLS ServerHello" in script
    assert "pfSense/HAProxy/Snort" in script


def test_truenas_ui_explains_cloudflare_and_pfsense_path_independence() -> None:
    truenas = (_ASSET_DIR / "api-truenas.js").read_text(encoding="utf-8")
    pfsense = (_ASSET_DIR / "api-pfsense-security-posture.js").read_text(encoding="utf-8")

    assert "Cloudflare Tunnel is not on the TrueNAS :7000" in truenas
    assert "hostname HTTPS" in truenas
    assert "healthy pfSense control plane does not by itself prove" in pfsense
    assert "WAN ingress is degraded" in pfsense


def test_sickz_fallback_does_not_infer_green_without_policy_enrichment() -> None:
    script = (_ASSET_DIR / "api-sickz-row-state.js").read_text(encoding="utf-8")

    assert 'typeof check.expected_reachable === "boolean"' in script
    assert 'return check.expected_reachable ? "yellow" : "red";' in script
    assert "Policy enrichment unavailable" in script
    assert 'if (check.reachable === false) return "green";' not in script


def test_sickz_summary_cannot_be_green_when_policy_enrichment_is_missing() -> None:
    script = (_ASSET_DIR / "api-sickz.js").read_text(encoding="utf-8")

    assert "anyExpectedIntentWithoutPolicy" in script
    assert "full exposure policy enrichment is unavailable" in script


def test_owner_ui_session_assets_and_locked_dashboard_state() -> None:
    page = (_ASSET_DIR.parent / "navigation.py").read_text(encoding="utf-8")
    owner_asset = (_ASSET_DIR / "api-owner-session.js").read_text(encoding="utf-8")
    board = (_ASSET_DIR / "api-health-board.js").read_text(encoding="utf-8")
    core = (_ASSET_DIR / "api-health-core.js").read_text(encoding="utf-8")
    assert 'id="owner-session-login"' in page
    assert 'id="owner-session-key" type="password"' in page
    assert "ownerSessionAvailable()" in owner_asset
    assert "localStorage" not in owner_asset
    assert "sessionStorage" not in owner_asset
    assert 'fetch("/api/homelab-services"' not in (_ASSET_DIR / "api-health-ui-operator-followup.js").read_text(encoding="utf-8")
    # #370: anonymous read-only diagnostics replaced the owner-only gate.
    assert "if (!(await diagnosticsReadAvailable()))" in board
    assert "Detailed diagnostics are unavailable." in board
    assert 'error.code = "owner_session_required";' in board
    fetch_error = (_ASSET_DIR / "api-health-fetch-error.js").read_text(encoding="utf-8")
    assert "Detailed diagnostics (access unavailable|are unavailable)" in fetch_error
    assert "limited public inventory may still be accessible" in fetch_error
    assert "Owner only" not in core


def test_limited_service_overview_asset_is_public_only_and_distinct() -> None:
    page = (_ASSET_DIR.parent / "ui.py").read_text(encoding="utf-8")
    bootstrap = (_ASSET_DIR / "api-health.js").read_text(encoding="utf-8")
    script = (_ASSET_DIR / "api-public-services.js").read_text(encoding="utf-8")
    assert 'id="public-services-panel"' in page
    assert 'id="public-services-list"' in page
    assert 'from "./api-public-services.js"' in bootstrap
    assert 'fetch("/api/ui/services"' in script
    assert "ownerSessionAvailable()" in bootstrap
    assert "textContent = service.name" in script
    assert "document.createTextNode" not in script
    assert "innerHTML" not in script
    assert "X-Diagnostics-Key" not in script
    assert "localStorage" not in script
    assert "pendingRetries >= 5" in script
    assert "document.hidden" in script
    assert "CLOUD_RECHECK_MS = 180000" in script
    assert "Owner only" not in (_ASSET_DIR / "api-health-core.js").read_text(encoding="utf-8")
    assert "renderPublicSummary(rows.length ? counts : null, rows.length)" in script
    assert 'document.getElementById("service-health-overview")' in script
    assert '"Healthy"' in script and '"Degraded"' in script
    assert '"Failed"' in script and '"Unconfirmed / Scheduled"' in script
    assert "cards.length !== 5" in script
    assert "value.textContent = values[index]" in script
    assert "renderPublicSummary(null, 0)" in script
    assert 'if (ownerAuthenticated || panel.dataset.publicServicesInitialized === "1")' in script


def test_limited_service_overview_never_claims_stale_health() -> None:
    script = (_ASSET_DIR / "api-public-services.js").read_text(encoding="utf-8")
    assert 'payload.boardState === "fresh"' in script
    assert "reconcilePublicObservation(payload, previous)" in script
    assert 'rows.map((service) => ({ ...service, state: "unknown" }))' in script
    assert 'historical ? "historical" : service.state' in script
    assert "readPublicObservation(storage)" in script
    assert "clearPublicObservation(storage)" in script
    assert "localStorage" not in script


def test_public_landing_never_prompts_anonymous_visitors_for_owner_signin() -> None:
    """Default page must show the service directory, not a login or denied board."""
    bootstrap = (_ASSET_DIR / "api-health.js").read_text(encoding="utf-8")
    visibility = (_ASSET_DIR / "api-health-visibility.js").read_text(encoding="utf-8")
    catalog = (_ASSET_DIR / "api-public-services.js").read_text(encoding="utf-8")
    html = TestClient(_create_test_api_app()).get("/api").text

    assert 'id="shared-profile" class="shared-disclosure shared-profile"' in html
    assert 'id="owner-session-panel"' in html
    assert 'id="owner-readonly-detail" hidden' in html
    assert 'id="truenas-platform" hidden' in html
    assert 'id="runtime-topology"' in html
    assert "#owner-session-panel[hidden]" in (_ASSET_DIR / "api-health.css").read_text(encoding="utf-8")
    assert "const params = new URLSearchParams(window.location.search);" in bootstrap
    assert 'const operatorMode = params.get("operator") === "1";' in bootstrap
    assert 'params.get("ui_full") === "1" || operatorMode' in bootstrap
    assert "visibility.applyAccessVisibility({ operatorMode, authenticated, readable });" in bootstrap
    assert "panel.hidden = !operatorMode" not in visibility
    # #370: private sections follow diagnostics readability, not OWNER sign-in.
    assert "element.hidden = !readable;" in visibility
    assert "if (!authenticated) {" in visibility
    assert bootstrap.index("await installPublicServiceOverview();") < bootstrap.index("installHealthBoardController();")
    assert "visibility.enterReadOnlyInventory();" in bootstrap
    assert "Public read-only service inventory" in visibility
    assert 'fetch("/api/ui/services"' in catalog
    assert 'if (ownerAuthenticated || panel.dataset.publicServicesInitialized === "1")' in catalog
    assert "historical only, not current" in catalog
    assert "operatorMode" in bootstrap


def _create_test_api_app() -> FastAPI:
    app = FastAPI(version="test")
    register_routes(app)
    return app


def test_pages_load_every_module_from_one_content_address() -> None:
    """An imported module must never come from the cache of an earlier release."""
    app = FastAPI(version="test-version")
    register_routes(app)
    client = TestClient(app)

    for page in ("/", "/api", "/api/topology"):
        links = re.findall(r'(?:src|href)="(/api/assets/[^"]+)"', client.get(page).text)
        assert links, page
        assert all(link.startswith(f"{VERSIONED_PATH}/") for link in links), links

    versioned = client.get(asset_url("home-operations.js"))
    assert versioned.status_code == 200
    assert versioned.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert "pragma" not in versioned.headers
    assert versioned.content == client.get(f"{ASSETS_PATH}/home-operations.js").content
    # Relative imports inherit the address; an absolute one would escape it.
    for script in _ASSET_DIR.glob("*.js"):
        assert ASSETS_PATH not in script.read_text(encoding="utf-8"), script.name


def test_unknown_release_or_file_is_never_cached_as_immutable() -> None:
    app = FastAPI(version="test-version")
    register_routes(app)
    client = TestClient(app)

    for path in (f"{ASSETS_PATH}/r-{'0' * 16}/home-operations.js", asset_url("missing.js"), asset_url("../ui.py")):
        response = client.get(path)
        assert response.status_code == 404, path
        assert "immutable" not in response.headers.get("cache-control", "")


def test_revision_follows_names_and_contents(tmp_path: Path) -> None:
    (tmp_path / "a.js").write_text("one", encoding="utf-8")
    first = assets_revision(tmp_path)
    assert first == assets_revision(tmp_path)
    (tmp_path / "a.js").write_text("two", encoding="utf-8")
    second = assets_revision(tmp_path)
    (tmp_path / "a.js").rename(tmp_path / "b.js")
    assert len({first, second, assets_revision(tmp_path), ASSETS_REVISION}) == 4
