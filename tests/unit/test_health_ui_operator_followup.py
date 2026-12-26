"""Static contracts for the health-board operator follow-up."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "nabla" / "api" / "assets"


def test_operator_followup_is_installed_after_other_health_ui_layers() -> None:
    entrypoint = (ASSETS / "api-health.js").read_text(encoding="utf-8")

    assert 'from "./api-health-ui-operator-followup.js"' in entrypoint
    assert entrypoint.index("installHealthUiOperatorFollowup();") > entrypoint.index(
        "installHealthUiProbeExplanations();",
    )


def test_truenas_core_drilldown_is_pinned_outside_service_filter_results() -> None:
    source = (ASSETS / "api-health-ui-operator-followup.js").read_text(
        encoding="utf-8",
    )

    assert 'getElementById("truenas-platform")' in source
    assert "panel.hidden = false" in source
    assert 'panel.dataset.filterPinned = "true"' in source
    assert "group.hidden = false" in source
    assert "group.open = true" not in source  # user disclosure is not reset by refresh/filter
    assert 'document.addEventListener("service-filter-changed", schedule)' in source


def test_pfsense_posture_renders_latest_and_keeps_bounded_open_history() -> None:
    source = (ASSETS / "api-pfsense-security-posture.js").read_text(
        encoding="utf-8",
    )

    assert "HISTORY_LIMIT = 50" in source
    assert "container.replaceChildren()" in source
    assert "pfsense-security-posture-history" in source
    assert "postureHistory.splice(HISTORY_LIMIT)" in source
    assert "let historyOpen = false" in source
    assert "details.open = historyOpen" in source
    assert "historyOpen = details.open" in source
    assert 'state === "in_path"' in source
    assert 'state === "warn" || state === "in_path" || state === "observed"' in source
    assert "path evidence, not a block or failure" in source
    assert "informational/warning rather than green health" in source
    assert 'dns.control_plane_state === "slow"' in source
    assert '"pfSense API"' in source
    assert "deeper posture fan-out was skipped to protect the appliance" in source


def test_flow_links_public_dns_cloudflare_and_truenas_api_diagnostics() -> None:
    source = (ASSETS / "api-health-ui-operator-followup.js").read_text(
        encoding="utf-8",
    )

    assert 'document.createTextNode("Public DNS · ")' in source
    assert "CLOUDFLARE_ICON" in source
    assert '"cloudflare"' in source
    assert 'label.includes("truenas api")' in source
    assert "openTrueNasDiagnostics" in source


def test_local_flow_keeps_pfsense_as_dns_and_haproxy_dependency() -> None:
    source = (ASSETS / "api-health-ui-operator-followup.js").read_text(
        encoding="utf-8",
    )

    assert "ensureLocalPfSenseFlowStage" in source
    assert 'pathMode !== "direct_lan"' in source
    assert '"pfSense LAN services"' in source
    assert "check?.transport_reachable === true" in source
    assert 'return "warn"' in source
    assert "internal DNS/Unbound + HAProxy" in source
    assert "does not claim every direct-LAN packet traverses PF/WAN rules" in source
    assert "observeTrueNasPipeline()" in source


def test_legacy_catalog_is_not_fetched_from_public_dashboard() -> None:
    source = (ASSETS / "api-health-ui-operator-followup.js").read_text(
        encoding="utf-8",
    )

    assert 'fetch("/api/homelab-services"' not in source
    assert "replaceLegacyExposureLabels" not in source
    assert "loadCatalog()" not in source


def test_cloudflare_inventory_failure_is_not_rendered_as_zero_inventory() -> None:
    source = (ASSETS / "api-health-ui-operator-followup.js").read_text(
        encoding="utf-8",
    )

    assert 'family.success === false || family.state === "error"' in source
    assert "inventory unavailable" in source
    assert "Access Apps and Policies Read" in source
    assert "Access Service Tokens Read" in source


def test_local_runtime_notices_and_pfsense_evidence_are_reconciled() -> None:
    source = (ASSETS / "api-health-ui-operator-followup.js").read_text(
        encoding="utf-8",
    )

    assert "HOMELAB_INTERNAL_PROBES_ENABLED=false" in source
    assert "RUNTIME_DIAGNOSTICS_ENABLED=false" in source
    assert 'fetch("/v1/runtime/metadata"' in source
    assert '["local", "homelab"].includes' in source
    assert "pfSense REST/API reachability is independently confirmed" in source
    assert 'led.className = "health-led health-led--blue"' in source


def test_probe_evidence_plane_links_and_truenas_lan_target_are_reconciled() -> None:
    source = (ASSETS / "api-health-ui-operator-followup.js").read_text(
        encoding="utf-8",
    )

    assert 'querySelectorAll(".service-probe-strip [data-probe-kind]")' in source
    assert "badges.reverse()" in source
    assert 'querySelectorAll(":scope > .health-row-telemetry")' in source
    assert ".service-probe-plane-label--public" in source
    assert ".service-probe-plane-label--lan" in source
    assert "strong.replaceChildren(link)" in source
    assert "trueNasLanUrl" in source
    assert "reconcileTrueNasLanTarget" in source
    assert "https://${internal.host}:${internal.port}/" in source


def test_responsive_css_stabilizes_metrics_and_uses_full_desktop_width() -> None:
    stylesheet = (ASSETS / "api-health-ui-responsive-followup.css").read_text(
        encoding="utf-8",
    )

    assert "font-variant-numeric: tabular-nums" in stylesheet
    assert ".service-detail-metric strong" in stylesheet
    assert "min-height: 1.2rem" in stylesheet
    assert ".service-provider-item > div > span" in stylesheet
    assert "width: 430px" in stylesheet
    assert "left: 0" in stylesheet
    assert "margin-left: 410px" in stylesheet
    assert "body.health-ui--workstation main" in stylesheet
    assert "max-width: none" in stylesheet
    assert "grid-template-columns: minmax(360px, 440px) minmax(0, 1fr)" in stylesheet
    assert "grid-template-columns: repeat(3, minmax(0, 1fr))" in stylesheet
    assert ".health-legend-hover" in stylesheet


def test_mobile_filter_navigation_is_compact_and_truenas_flow_is_centered() -> None:
    stylesheet = (ASSETS / "api-health-ui-final-followup.css").read_text(
        encoding="utf-8",
    )

    assert "#service-section-navigation.service-filter-health-summary" in stylesheet
    assert "grid-template-columns: repeat(4, minmax(0, 1fr));" in stylesheet
    assert "!important" not in stylesheet
    assert ".service-filter-global-heading p" in stylesheet
    assert "#service-section-navigation.service-section-navigation" in stylesheet
    assert "display: flex" in stylesheet
    assert "flex-flow: row nowrap" in stylesheet
    assert "overflow-x: auto" in stylesheet
    assert "touch-action: pan-x" in stylesheet
    assert ".service-filter--global" in stylesheet
    assert "box-sizing: border-box" in stylesheet
    assert "max-width: 100%" in stylesheet
    assert "overflow-x: clip" in stylesheet
    assert ".health-row" in stylesheet
    assert "padding-right: 0.55rem" in stylesheet
    assert ".health-row-telemetry" in stylesheet
    assert "width: auto" in stylesheet
    assert ".service-probe-table" in stylesheet
    assert "width: max-content" in stylesheet
    assert "min-width: 100%" in stylesheet
    assert "#service-section-navigation .service-filter-health-chip" in stylesheet
    assert "min-height: 44px" in stylesheet
    assert ".truenas-pipeline" in stylesheet
    assert "justify-content: safe center" in stylesheet


def test_truenas_drilldown_starts_with_heading_in_viewport() -> None:
    followup = (ASSETS / "api-health-ui-operator-followup.js").read_text(
        encoding="utf-8",
    )
    css = (ASSETS / "api-truenas.css").read_text(encoding="utf-8")
    navigation = followup.split("function openTrueNasDiagnostics()", maxsplit=1)[1]
    navigation = navigation.split("function filterIsActive()", maxsplit=1)[0]
    assert 'scrollIntoView({ behavior: "smooth", block: "start" })' in navigation
    assert 'block: "center"' not in navigation
    assert "scroll-margin-top: 1rem" in css
    assert "max-width: 100%" in css
    assert "overscroll-behavior-x: contain" in css
