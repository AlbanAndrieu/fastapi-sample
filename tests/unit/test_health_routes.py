"""FastAPI route contracts after the Site Backstage v2 catalog cutover."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from nabla.api.health_routes import register_health_routes


def _paths(app: FastAPI) -> list[str]:
    return [route.path for route in app.routes if hasattr(route, "path")]


def test_health_routes_register_v2_without_legacy_catalog() -> None:
    app = FastAPI()
    register_health_routes(app)
    paths = _paths(app)
    expected = {
        "/api/site/catalog/v2",
        "/api/site/health/v2",
        "/api/ui/services",
        "/api/public-topology",
        "/api/homelab-topology",  # Private topology UI still consumes this view.
        "/api/homelab/health",
        "/api/homelab/probes",
        "/api/health-board",
        "/api/health-board/cache/reset",
        "/livez",
        "/readyz",
        "/healthz",
        "/sickz",
        "/sentry-debug",
    }
    for path in expected:
        assert paths.count(path) == 1, path
    assert "/api/homelab/declared-services" not in paths
    assert "/api/homelab-services" not in paths
    assert "/api/public-homelab/v1" not in paths


def test_health_routes_keep_openapi_tags() -> None:
    app = FastAPI()
    register_health_routes(app)
    tagged = {
        route.path: set(route.tags or [])
        for route in app.routes
        if getattr(route, "path", None)
        in {
            "/api/homelab-topology",
            "/api/homelab/health",
            "/api/homelab/probes",
            "/api/health-board",
            "/livez",
            "/readyz",
            "/healthz",
            "/sickz",
        }
    }
    assert tagged["/api/homelab-topology"] == {"Homelab"}
    assert tagged["/api/homelab/health"] == {"Homelab", "Health"}
    assert tagged["/api/homelab/probes"] == {"Homelab", "Health", "TrueNAS"}
    assert tagged["/api/health-board"] == {"Health"}
    for path in ("/livez", "/readyz", "/healthz", "/sickz"):
        assert tagged[path] == {"Health"}


def test_health_routes_have_unique_operation_ids() -> None:
    app = FastAPI()
    register_health_routes(app)
    operation_ids = [route.operation_id for route in app.routes if getattr(route, "operation_id", None) is not None]
    assert len(operation_ids) == len(set(operation_ids))


def test_private_topology_remains_typed_and_legacy_http_absent() -> None:
    app = FastAPI()
    register_health_routes(app)
    schema = app.openapi()
    topology_schema = schema["paths"]["/api/homelab-topology"]["get"]
    body_schema = topology_schema["responses"]["200"]["content"]["application/json"]["schema"]
    assert body_schema == {"$ref": "#/components/schemas/HomelabTopology"}
    assert "/api/homelab/declared-services" not in schema["paths"]
    assert "/api/homelab-services" not in schema["paths"]
    assert "/api/public-homelab/v1" not in schema["paths"]


def test_application_openapi_excludes_retired_catalog_routes(test_app) -> None:
    response = test_app.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/homelab-services" not in paths
    assert "/api/public-homelab/v1" not in paths
    assert "/api/homelab-topology" in paths
    assert "/api/homelab/health" in paths
    assert "/api/homelab/probes" in paths


def test_flag_cannot_reregister_retired_routes(test_app, monkeypatch) -> None:
    monkeypatch.setenv("HOMELAB_V1_HTTP_ENABLED", "true")
    assert "/api/homelab-services" not in _paths(test_app.app)
    assert "/api/public-homelab/v1" not in _paths(test_app.app)


def test_ctem_owner_gate_and_independent_sections(monkeypatch) -> None:
    from nabla.api import crypto_evidence, health_routes, sast_evidence

    authorized = False
    calls: list[str] = []

    def read_sast() -> dict:
        calls.append("sast")
        return sast_evidence.unavailable("NOT_RUN")

    def read_reimport() -> dict:
        calls.append("reimport")
        return sast_evidence.reimport_unavailable("NOT_RUN")

    def read_crypto() -> dict:
        calls.append("crypto")
        return crypto_evidence.unavailable("STALE_OR_MISSING_REPORT")

    monkeypatch.setattr(health_routes, "owner_ui_authenticated", lambda *_args: authorized)
    monkeypatch.setattr(health_routes, "get_settings", object)
    monkeypatch.setattr(sast_evidence, "read_sast_evidence", read_sast)
    monkeypatch.setattr(sast_evidence, "read_sast_reimport_evidence", read_reimport)
    monkeypatch.setattr(crypto_evidence, "read_crypto_evidence", read_crypto)
    app = FastAPI()
    register_health_routes(app)
    path = "/api/homelab/ctem-evidence"
    assert path not in app.openapi()["paths"]
    with TestClient(app) as client:
        denied = client.get(path)
        assert denied.status_code == 403
        assert calls == []
        assert "no-store" in denied.headers["cache-control"]
        authorized = True
        accepted = client.get(path)
        assert accepted.status_code == 200
        assert "no-store" in accepted.headers["cache-control"]
        assert accepted.json()["status"] == "EVIDENCE_ONLY"
        assert accepted.json()["sast"]["status"] == "NOT_RUN"
        assert accepted.json()["sast"]["counts"] is None
        assert accepted.json()["sast_reimport"]["status"] == "NOT_RUN"
        assert accepted.json()["sast_reimport"]["action_counts"] is None
        assert accepted.json()["sast_correlation"]["status"] == "NOT_RUN"
        assert accepted.json()["sast_correlation"]["closure_authorized"] is False
        assert accepted.json()["crypto"]["status"] == "STALE_OR_MISSING_REPORT"
        assert accepted.json()["closure_authorized"] is False
        assert calls == ["sast", "reimport", "crypto"]
        authorized = False
        assert client.get(path).status_code == 403
        assert calls == ["sast", "reimport", "crypto"]

def test_sast_owner_gate_no_source_read_when_denied(monkeypatch) -> None:
    from nabla.api import health_routes, sast_evidence

    authorized = False
    calls: list[str] = []

    def reader() -> dict:
        calls.append("read")
        return sast_evidence.unavailable("NOT_RUN")

    def authenticated(*_args) -> bool:
        return authorized

    monkeypatch.setattr(health_routes, "owner_ui_authenticated", authenticated)
    monkeypatch.setattr(health_routes, "get_settings", object)
    monkeypatch.setattr(sast_evidence, "read_sast_evidence", reader)
    app = FastAPI()
    register_health_routes(app)
    path = "/api/homelab/sast-evidence"
    assert path not in app.openapi()["paths"]
    with TestClient(app) as client:
        denied = client.get(path)
        assert denied.status_code == 403
        assert calls == []
        assert "no-store" in denied.headers["cache-control"]
        authorized = True
        accepted = client.get(path)
        assert accepted.status_code == 200
        assert "no-store" in accepted.headers["cache-control"]
        assert accepted.json()["status"] == "NOT_RUN"
        assert accepted.json()["counts"] is None
        assert accepted.json()["closure_authorized"] is False
        assert calls == ["read"]
        authorized = False
        assert client.get(path).status_code == 403
        assert calls == ["read"]


def test_ctem_correlates_only_matching_declared_snapshots(monkeypatch) -> None:
    from nabla.api import crypto_evidence, health_routes, sast_evidence

    baseline = {
        **sast_evidence.unavailable("OBSERVATION_ONLY"),
        "after_revision": "e" * 40,
        "native_report_sha256": "1" * 64,
    }
    receipt = {
        **sast_evidence.reimport_unavailable("PROCESSED_OBSERVED_UNVERIFIED"),
        "revision": "e" * 40,
        "report_sha256": "1" * 64,
    }
    monkeypatch.setattr(health_routes, "owner_ui_authenticated", lambda *_: True)
    monkeypatch.setattr(health_routes, "get_settings", object)
    monkeypatch.setattr(sast_evidence, "read_sast_evidence", lambda: baseline)
    monkeypatch.setattr(sast_evidence, "read_sast_reimport_evidence", lambda: receipt)
    monkeypatch.setattr(
        crypto_evidence,
        "read_crypto_evidence",
        lambda: crypto_evidence.unavailable("NOT_RUN"),
    )
    app = FastAPI()
    register_health_routes(app)
    with TestClient(app) as client:
        response = client.get("/api/homelab/ctem-evidence")
        assert response.status_code == 200
        assert "no-store" in response.headers["cache-control"]
        correlation = response.json()["sast_correlation"]
        assert correlation["status"] == "CORRELATED_UNVERIFIED"
        assert correlation["revision_match"] is True
        assert correlation["report_match"] is True
        assert correlation["closure_authorized"] is False
        assert correlation["runtime_verified"] is False
        assert response.json()["lifecycle_verified"] is False

