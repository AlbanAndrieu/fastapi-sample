"""Migration contracts: root is not the synthetic-sensor or notes page."""

from pathlib import Path

from fastapi.testclient import TestClient

from nabla.app_factory import create_minimal_app


ROOT = Path(__file__).resolve().parents[2]


def test_minimal_application_root_is_db_independent() -> None:
    app = create_minimal_app()
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "Operations Overview" in response.text
    assert "home-operations.js" in response.text
    assert "Sensor Dashboard" not in response.text
    assert "tempChart" not in response.text


def test_legacy_sensor_routes_are_not_the_root() -> None:
    source = (ROOT / "nabla/api/demo/sensor.py").read_text(encoding="utf-8")
    assert '@router.get("/demo/sensors"' in source
    assert '@router.get("/", response_class=HTMLResponse' not in source
    assert '"sensor_demo.html"' in source


def test_sensor_demo_and_heavy_charts_remain_off_the_main_page() -> None:
    root = (ROOT / "templates/index.html").read_text(encoding="utf-8")
    demo = (ROOT / "templates/sensor_demo.html").read_text(encoding="utf-8")
    assert "home-operator-detail" in root
    assert "{{ shared_navigation | safe }}" in root
    assert 'href="/api?operator=1"' not in root
    assert "Pressure" not in root
    assert "Humidity" not in root
    assert "tempChart" in demo
    assert "humidityChart" in demo
    assert "pressureChart" in demo


def test_main_dashboard_uses_existing_endpoint_contracts_without_direct_promql() -> None:
    script = (ROOT / "nabla/api/assets/home-operations.js").read_text(encoding="utf-8")
    assert 'fetchJSON("/api/ui/services")' in script
    assert 'fetchJSON("/api/ui/session"' in script
    assert 'fetchJSON("/api/health-board"' in script
    assert 'fetchJSON("/api/topology-telemetry"' in script
    assert 'fetchJSON("/api/home/appliance/pulse"' in script
    assert "projectAppliancePulse" in script
    assert "prometheus.albandrieu.com" not in script
    assert "172.17." not in script
    assert "localStorage" not in script
    assert "Chart(" not in script
    assert "Math.random" not in script


def test_operations_home_is_standalone_and_has_a_local_only_csp() -> None:
    markup = (ROOT / "templates/index.html").read_text(encoding="utf-8")
    router = (ROOT / "nabla/routes.py").read_text(encoding="utf-8")
    assert '<html lang="fr">' in markup
    assert '{% extends "base.html" %}' not in markup
    assert "asset_url('home-operations.js')" in markup
    assert "asset_url('home-operations.css')" in markup
    assert "cdn.jsdelivr.net" not in markup
    assert "unpkg.com" not in markup
    assert "Content-Security-Policy" in router
    assert "script-src 'self'" in router
    assert "connect-src 'self'" in router
    assert "frame-ancestors 'none'" in router


def test_owner_resource_comparison_is_not_public_and_uses_existing_telemetry() -> None:
    markup = (ROOT / "templates/index.html").read_text(encoding="utf-8")
    script = (ROOT / "nabla/api/assets/home-operations.js").read_text(encoding="utf-8")
    telemetry = (ROOT / "nabla/api/topology_telemetry.py").read_text(encoding="utf-8")
    assert markup.index('id="home-operator-detail" hidden') < markup.index('id="home-footprint-bars"')
    assert 'id="home-footprint-metric"' in markup
    assert 'value="fs_bytes"' in markup
    assert 'id="home-pfsense-flow"' in markup
    assert "projectServiceFootprint" in script
    assert "projectAggregateNetworkFlow" in script
    assert 'fetchJSON("/api/topology-telemetry"' in script
    assert "container_fs_usage_bytes" in telemetry
    assert "Math.random" not in script
    assert 'fetchJSON("/api/v1/query' not in script


def test_root_head_carries_the_strix_domain_verification_tag() -> None:
    app = create_minimal_app()
    with TestClient(app) as client:
        response = client.get("/")
    head = response.text.split("</head>", 1)[0]
    # Strix vérifie la propriété du domaine par cette balise dans le <head> de la page d'accueil.
    assert 'name="strix-verification"' in head
    assert 'content="strix-verify-aa3a5a237dc56236fae8c13bd97b199a"' in head
