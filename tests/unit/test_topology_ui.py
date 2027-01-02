"""Contracts for the standalone Cytoscape homelab topology screen."""

from pathlib import Path

from nabla.api.topology_ui import render_topology_page
from nabla.api.ui import render_api_root_page
from nabla.api.ui_assets import asset_url

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "nabla" / "api" / "assets"


def test_topology_page_is_separate_from_health_dashboard() -> None:
    page = render_topology_page(title_suffix="test", app_version="1.2.3")

    assert "Homelab topology" in page
    assert 'href="/api"' in page
    assert 'href="/api/public-topology"' in page
    assert asset_url("api-topology.css") in page
    assert asset_url("api-topology.js") in page
    assert 'id="health-board"' not in page


def test_topology_page_pins_cytoscape_with_subresource_integrity() -> None:
    page = render_topology_page(title_suffix="test", app_version="1.2.3")

    assert "/cytoscape/3.33.1/cytoscape.min.js" in page
    assert 'integrity="sha512-' in page
    assert 'crossorigin="anonymous"' in page
    assert 'referrerpolicy="no-referrer"' in page
    assert "latest" not in page


def test_topology_page_separates_dependency_and_network_path_views() -> None:
    page = render_topology_page(title_suffix="test", app_version="1.2.3")

    assert 'id="topology-view-preset"' in page
    assert '<option value="dependencies" selected>Dependencies</option>' in page
    assert '<option value="network-paths">Network paths</option>' in page
    assert '<option value="all">All relations</option>' in page
    assert "network/service relations" in page
    assert "network path" in page


def test_topology_page_exposes_canonical_lifecycle_without_deriving_start_order() -> None:
    page = render_topology_page(title_suffix="test", app_version="1.2.3")
    script = (ASSETS / "api-topology.js").read_text(encoding="utf-8")

    assert 'id="topology-lifecycle-filter"' in page
    for phase in (
        "bootstrap-runtime",
        "foundation",
        "network-edge",
        "primary-data",
        "secondary-data",
        "platform-services",
        "applications",
    ):
        assert f'value="{phase}"' in page
    assert "do not reproduce the operational start planner" in page
    assert 'addDetail(list, "Runtime provider"' in script
    assert 'addDetail(list, "TrueNAS App"' in script
    assert '"Lifecycle phase"' in script
    assert '"Lifecycle priority"' in script
    assert "startOrder" not in script
    assert "startupOrder" not in script


def test_topology_health_overlay_reuses_server_authoritative_evidence() -> None:
    page = render_topology_page(title_suffix="test", app_version="1.2.3")
    topology = (ASSETS / "api-topology.js").read_text(encoding="utf-8")
    overlay = (ASSETS / "api-topology-health.js").read_text(encoding="utf-8")

    assert 'id="topology-health-overlay"' in page
    assert '<option value="off">Declared only</option>' in page
    assert '<option value="on">Overlay health</option>' in page
    assert "never probes services from the browser" in page
    assert 'from "./api-topology-health.js"' in topology
    assert 'from "./api-health-board.js"' in overlay
    assert 'from "./api-health-dependency.js"' in overlay
    assert "fetchHealthBoard()" in overlay
    assert "snapshot?.homelab?.services" in overlay
    assert "effective_state" in overlay
    # A night-window App outside its window keeps its purple state, not grey.
    assert '"scheduled"' in overlay
    assert "local_state" in overlay
    assert "dependency_evidence" in overlay
    assert "target_state" in overlay
    assert "fetch(" not in overlay
    assert "XMLHttpRequest" not in overlay


def test_required_edge_overlay_uses_dependency_evidence_only() -> None:
    overlay = (ASSETS / "api-topology-health.js").read_text(encoding="utf-8")
    start = overlay.index("function requiredEdgeState(")
    end = overlay.index("function setNodeHealth(", start)
    required_edge = overlay[start:end]

    assert 'String(entry?.target || "") === String(target)' in required_edge
    assert 'String(entry?.relation_type || "") === String(relationType)' in required_edge
    assert "match.target_state" in required_edge
    assert "hostname" not in required_edge.lower()
    assert "url.includes(" not in required_edge
    assert 'edge.data("strength") !== "required"' in overlay


def test_topology_client_reuses_declared_contract_and_classification() -> None:
    script = (ASSETS / "api-topology.js").read_text(encoding="utf-8")

    assert 'from "./api-service-classification.js"' in script
    assert 'from "./api-topology-data.js"' in script
    assert 'from "./api-topology-filter-state.js"' in script
    assert "analyzeTopology(topology)" in script
    assert "transitiveDependents" in script
    assert "directDependencies" in script
    assert "relationFamily(relation.type)" in script
    assert "presetAllowsRelation(type, preset)" in script
    assert "window.cytoscape" in script
    assert 'strength = "optional"' in script
    assert 'name: "cose"' in script


def test_shared_topology_loader_uses_public_projection_only() -> None:
    script = (ASSETS / "api-topology-data.js").read_text(encoding="utf-8")

    assert 'fetchJson("/api/public-topology")' in script
    assert "/api/homelab-topology" not in script
    assert "/api/homelab/declared-services" not in script
    assert 'source: "public-topology-unavailable"' in script
    assert 'endpoint: "/api/public-topology"' in script
    assert 'cache: "no-store"' in script


def test_topology_route_is_registered_without_changing_api_page() -> None:
    routes = (ROOT / "nabla" / "routes.py").read_text(encoding="utf-8")
    api_page = (ROOT / "nabla" / "api" / "ui.py").read_text(encoding="utf-8")

    assert 'app.get("/api/topology"' in routes
    assert "_register_topology_dashboard(app, database=database)" in routes
    assert "render_topology_page(" in routes
    assert 'href="/api/topology">Topology</a>' in render_api_root_page(title_suffix=None, app_version="test")
    assert "cytoscape" not in api_page.lower()


def test_topology_keeps_declared_data_visible_when_cytoscape_is_unavailable() -> None:
    script = (ASSETS / "api-topology.js").read_text(encoding="utf-8")
    stylesheet = (ASSETS / "api-topology.css").read_text(encoding="utf-8")

    assert script.index("const topology = await fetchTopology();") < script.index(
        'if (typeof window.cytoscape !== "function")',
    )
    assert "renderDeclaredFallback(topology, container)" in script
    assert "Declared topology loaded" in script
    assert "interactive graph library is unavailable" in script
    assert ".topology-graph--fallback" in stylesheet
    assert ".topology-fallback-node" in stylesheet


def test_shared_topology_loader_uses_public_sanitized_contract() -> None:
    script = (ASSETS / "api-topology-data.js").read_text(encoding="utf-8")

    assert 'fetchJson("/api/public-topology")' in script
    assert "/api/homelab-topology" not in script
    assert "/api/homelab/declared-services" not in script
    assert 'source: "public-topology-unavailable"' in script
