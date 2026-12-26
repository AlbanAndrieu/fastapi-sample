"""Static contracts for projecting security posture as At risk without downtime."""

from pathlib import Path


ASSETS = Path(__file__).parents[2] / "nabla" / "api" / "assets"


def test_health_board_merges_cloudflare_risk_evidence() -> None:
    dependency = (ASSETS / "api-health-dependency.js").read_text(encoding="utf-8")

    assert '"risk_state"' in dependency
    assert '"risk_reasons"' in dependency
    assert '"exposure"' in dependency
    assert "at risk:" in dependency
    assert "risk unverified:" in dependency


def test_confirmed_security_posture_maps_to_at_risk_not_down() -> None:
    groups = (ASSETS / "api-service-groups.js").read_text(encoding="utf-8")

    assert "function postureAtRisk" in groups
    assert 'risk === "at_risk" || risk === "at-risk"' in groups
    assert 'policy === "warn" || policy === "fail"' in groups
    assert 'if (atRisk) return "At risk";' in groups
    assert 'localState === "fail"' in groups
    assert 'return "Down"' in groups
    assert "rowOutcomeOperational" in groups


def test_main_health_led_uses_amber_for_confirmed_posture_risk() -> None:
    health = (ASSETS / "api-health-core.js").read_text(encoding="utf-8")

    assert "function postureAtRisk" in health
    assert 'dependencyClass === "green" && postureAtRisk(check)' in health
    assert 'if (postureAtRisk(check)) return "yellow";' in health
    inventory = (ASSETS / "api-service-inventory.js").read_text(encoding="utf-8")
    assert "check?.risk_state" in health
    assert "check.risk_state" in inventory
    assert "check.risk_reasons" in inventory
    assert "check.exposure?.risk_state" in inventory
    assert "Attention required" in health
    assert "One or more services are at risk" not in health


def test_sickz_policy_failure_is_at_risk_not_a_service_outage() -> None:
    sickz = (ASSETS / "api-sickz.js").read_text(encoding="utf-8")
    row_state = (ASSETS / "api-sickz-row-state.js").read_text(encoding="utf-8")

    assert 'if (check.policy_status === "fail") return "yellow";' in row_state
    assert "at least one service is At risk" in sickz
    assert "service availability is evaluated separately" in sickz
    assert '["warn", "fail"].includes(check.policy_status)' in row_state


def test_truenas_drilldown_exposes_transport_contract_and_timeout_budgets() -> None:
    details = (ASSETS / "api-service-probe-details.js").read_text(encoding="utf-8")

    assert '"truenas"' in details
    assert "TrueNAS transport diagnostics" in details
    assert "Diagnostic contract" in details
    assert "Raw TCP/TLS timeout" in details
    assert "HTTP timeout" in details
    assert "API observer deadline" in details
    assert "TLS SNI / server name" in details
    assert "WebSocket endpoint" in details


def test_topology_unavailable_ui_names_public_endpoint() -> None:
    data = (ASSETS / "api-topology-data.js").read_text(encoding="utf-8")
    ui = (ASSETS / "api-topology.js").read_text(encoding="utf-8")

    assert 'endpoint: "/api/public-topology"' in data
    # Le message vit dans le module de données ; un refus 401/403 renvoie vers la session OWNER.
    assert "Topology unavailable" in data
    assert "topology.endpoint" in data
    assert "owner session" in data
    assert "topologyUnavailableMessage(topology)" in ui
