"""Backstage V2 runtime binding DTO; the retired services.json V1 schema is rejected."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from pydantic import ValidationError

from nabla.api.health_routes import _register_homelab_catalog_routes

from nabla.api.homelab_declared import (
    RuntimeServiceCatalogV2,
    _unavailable_catalog,
    _validation_error_summary,
    project_runtime_service_catalog_v2,
)
from nabla.api.site_architecture_catalog import load_catalog_snapshot


def _catalog_payload(**updates: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "schemaVersion": 2,
        "catalogRevision": "sha256:" + "a" * 64,
        "services": [],
    }
    payload.update(updates)
    return payload


def _profiled_service(profiles: list[str]) -> dict[str, object]:
    return {
        "id": "wazuh-forwarder",
        "name": "Wazuh forwarder",
        "kind": "service",
        "category": "security",
        "sourcePath": "apps/wazuh/compose.yml",
        "composeService": "wazuh-forwarder",
        "composeProfiles": profiles,
    }


def test_removed_declared_services_endpoint_is_not_registered() -> None:
    app = FastAPI()
    _register_homelab_catalog_routes(app)
    paths = {route.path for route in app.routes}
    assert "/api/site/catalog/v2" in paths
    assert "/api/homelab/declared-services" not in paths


def test_unavailable_catalog_fallback_never_reintroduces_v1_shape() -> None:
    fallback = _unavailable_catalog()
    wire = fallback.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert wire["schemaVersion"] == 2
    assert wire["catalogRevision"] == "unavailable"
    assert wire["services"] == []
    assert "version" not in wire
    assert "topologyVersion" not in wire


def test_runtime_catalog_is_v2_without_v1_schema_or_operator_graph_metadata() -> None:
    catalog = RuntimeServiceCatalogV2.model_validate(_catalog_payload())
    wire = catalog.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert wire == {
        "schemaVersion": 2,
        "catalogRevision": "sha256:" + "a" * 64,
        "services": [],
    }
    assert catalog.schema_version == 2


@pytest.mark.parametrize(
    "legacy",
    [
        {"version": 1},
        {"topologyVersion": 1},
        {"name": "Legacy declared services"},
        {"$schema": "./services.schema.json"},
        {"newUnknownField": True},
        {"schemaVersion": 1},
        {"schemaVersion": 3},
    ],
)
def test_runtime_catalog_rejects_v1_or_unknown_top_level_fields(legacy: dict) -> None:
    with pytest.raises(ValidationError):
        RuntimeServiceCatalogV2.model_validate(_catalog_payload(**legacy))


@pytest.mark.parametrize("old_field", ["environments", "lifecycle", "monitoring", "internalUrl", "url", "icon"])
def test_runtime_service_rejects_retired_v1_only_fields(old_field: str) -> None:
    service = _profiled_service(["forwarding"])
    service[old_field] = [] if old_field == "environments" else "obsolete"
    with pytest.raises(ValidationError):
        RuntimeServiceCatalogV2.model_validate(_catalog_payload(services=[service]))


def test_runtime_networks_and_retired_lifecycle_remain_explicit() -> None:
    service = {
        **_profiled_service(["forwarding"]),
        "status": "retired",
        "runtime": {
            "provider": "truenas-app",
            "containerService": "forwarder",
            "networks": ["intranet", "traefik_network"],
        },
    }
    catalog = RuntimeServiceCatalogV2.model_validate(_catalog_payload(services=[service]))
    row = catalog.services[0]
    assert row.runtime is not None
    assert row.runtime.networks == ["intranet", "traefik_network"]
    assert row.compose_profiles == ("forwarding",)
    assert row.status == "retired"
    assert catalog.model_dump(mode="json", by_alias=True)["services"][0]["composeProfiles"] == ["forwarding"]


def test_runtime_catalog_validation_summary_is_bounded() -> None:
    with pytest.raises(ValidationError) as failure:
        RuntimeServiceCatalogV2.model_validate(
            _catalog_payload(
                services=[
                    {
                        **_profiled_service(["forwarding", "forwarding"]),
                        "runtime": {
                            "provider": "truenas-app",
                            "containerService": "forwarder",
                            "networks": ["intranet", "intranet"],
                        },
                    },
                ],
            ),
        )
    summary = _validation_error_summary(failure.value)
    assert summary.startswith("errors=")
    assert "services.0" in summary
    assert "https://errors.pydantic.dev" not in summary
    assert len(summary) < 700


@pytest.mark.parametrize("revision", ["sha256:test", "main", "sha256:" + "g" * 64])
def test_runtime_catalog_requires_verified_revision(revision: str) -> None:
    with pytest.raises(ValidationError):
        RuntimeServiceCatalogV2.model_validate(_catalog_payload(catalogRevision=revision))
    fallback = RuntimeServiceCatalogV2.model_validate(_catalog_payload(catalogRevision="unavailable"))
    assert fallback.catalog_revision == "unavailable"


@pytest.mark.parametrize("profiles", [["security"], ["dsomm-baseline", "forwarding"]])
def test_runtime_catalog_accepts_unique_compose_profiles(profiles: list[str]) -> None:
    catalog = RuntimeServiceCatalogV2.model_validate(
        _catalog_payload(services=[_profiled_service(profiles)]),
    )
    assert catalog.services[0].compose_profiles == tuple(profiles)


@pytest.mark.parametrize("profiles", [[], [""], ["security", "security"]])
def test_runtime_catalog_rejects_invalid_compose_profiles(profiles: list[str]) -> None:
    with pytest.raises(ValidationError):
        RuntimeServiceCatalogV2.model_validate(
            _catalog_payload(services=[_profiled_service(profiles)]),
        )


def test_backstage_v2_runtime_projection_keeps_only_explicit_bindings() -> None:
    raw = {
        "schemaVersion": 2,
        "model": "backstage",
        "catalogRevision": "sha256:" + "c" * 64,
        "entities": [
            {
                "kind": "Component",
                "metadata": {"name": "example", "title": "Example", "tags": ["nist-protect", "security"]},
                "spec": {"type": "service"},
                "x-nabla": {
                    "runtime": {
                        "provider": "truenas-app",
                        "appId": "real-app",
                        "source": "catalog/catalog-info.yaml",
                    },
                },
            },
            {
                "kind": "Component",
                "metadata": {"name": "other"},
                "spec": {"type": "service"},
                "x-nabla": {
                    "runtime": {
                        "provider": "truenas-app",
                        "containerService": "worker",
                        "composeProfiles": ["forwarding"],
                        "source": "apps/other/compose.yml#services/worker",
                    },
                },
            },
            {"kind": "Component", "metadata": {"name": "logical"}, "spec": {"type": "service"}},
        ],
    }
    catalog = project_runtime_service_catalog_v2(raw)
    assert catalog.schema_version == 2
    assert catalog.catalog_revision == raw["catalogRevision"]
    assert len(catalog.services) == 2
    service, worker = catalog.services
    assert service.runtime is not None
    assert service.runtime.app_id == "real-app"
    assert service.compose_service is None
    assert service.security_functions == ["protect"]
    assert service.category == "security"
    assert worker.compose_service == "worker"
    assert worker.source_path == "apps/other/compose.yml"
    assert worker.compose_profiles == ("forwarding",)


def test_backstage_projection_never_falls_back_to_flat_v1() -> None:
    with pytest.raises(ValueError, match="requires Backstage v2"):
        project_runtime_service_catalog_v2({"version": 1, "services": []})


def test_packaged_v2_projection_preserves_every_explicit_runtime_binding() -> None:
    raw = load_catalog_snapshot()
    projected = project_runtime_service_catalog_v2(raw)
    expected = {entity["metadata"]["name"]: entity["x-nabla"]["runtime"] for entity in raw["entities"] if (entity.get("x-nabla") or {}).get("runtime") is not None}
    assert expected
    assert len(projected.services) == len(expected)
    for service in projected.services:
        binding = expected[service.service_id]
        assert service.runtime is not None
        assert service.runtime.provider == binding["provider"]
        assert service.runtime.app_id == binding.get("appId")
        assert service.runtime.container_service == binding.get("containerService")
        assert service.runtime.namespace == binding.get("namespace")
        assert service.runtime.workload == binding.get("workload")
    assert projected.catalog_revision == raw["catalogRevision"]
    assert "defectdojo-initializer" in {service.service_id for service in projected.services if service.kind == "job"}
