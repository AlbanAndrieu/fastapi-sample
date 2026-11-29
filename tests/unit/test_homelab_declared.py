"""Contract tests for code-owned declared service metadata."""

from pydantic import ValidationError
import pytest

from nabla.api.homelab_declared import RuntimeServiceCatalogV2


def _catalog(service: dict[str, object]) -> RuntimeServiceCatalogV2:
    return RuntimeServiceCatalogV2.model_validate(
        {
            "schemaVersion": 2,
            "catalogRevision": "sha256:" + "a" * 64,
            "services": [service],
        },
    )


def test_declared_service_preserves_presentation_and_security_metadata() -> None:
    catalog = _catalog(
        {
            "id": "wazuh",
            "name": "Wazuh",
            "kind": "siem",
            "category": "security",
            "presentationRole": "service",
            "criticality": "high",
            "securityFunctions": ["identify", "protect", "detect", "respond"],
            "sourcePath": "apps/wazuh/compose.yml",
            "composeService": "wazuh",
            "runtime": {
                "provider": "truenas-app",
                "containerService": "wazuh",
            },
        },
    )

    service = catalog.services[0]
    assert service.presentation_role == "service"
    assert service.criticality == "high"
    assert service.security_functions == [
        "identify",
        "protect",
        "detect",
        "respond",
    ]

    payload = catalog.model_dump(mode="json", by_alias=True, exclude_none=True)
    serialized = payload["services"][0]
    assert serialized["presentationRole"] == "service"
    assert serialized["criticality"] == "high"
    assert serialized["securityFunctions"] == [
        "identify",
        "protect",
        "detect",
        "respond",
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("presentationRole", "database"),
        ("criticality", "urgent"),
        ("securityFunctions", ["prevent"]),
    ],
)
def test_declared_service_rejects_unknown_metadata_values(
    field: str,
    value: object,
) -> None:
    service: dict[str, object] = {
        "id": "wazuh",
        "name": "Wazuh",
        "kind": "siem",
        "category": "security",
        "sourcePath": "apps/wazuh/compose.yml",
        "composeService": "wazuh",
        field: value,
    }

    with pytest.raises(ValidationError):
        _catalog(service)


def test_declared_service_rejects_duplicate_security_functions() -> None:
    with pytest.raises(ValidationError, match="securityFunctions must not contain duplicates"):
        _catalog(
            {
                "id": "wazuh",
                "name": "Wazuh",
                "kind": "siem",
                "category": "security",
                "securityFunctions": ["detect", "detect"],
                "sourcePath": "apps/wazuh/compose.yml",
                "composeService": "wazuh",
            },
        )


def test_declared_service_omits_absent_security_functions() -> None:
    catalog = _catalog(
        {
            "id": "redis",
            "name": "Redis",
            "kind": "cache",
            "category": "data",
            "sourcePath": "apps/redis/compose.yml",
            "composeService": "redis",
        },
    )

    payload = catalog.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert "securityFunctions" not in payload["services"][0]


def test_deleted_v1_environment_metadata_is_not_a_valid_runtime_binding() -> None:
    service: dict[str, object] = {
        "id": "fastapi-sample",
        "name": "FastAPI Sample",
        "kind": "api",
        "category": "development",
        "sourcePath": "apps/sample/compose.yml",
        "composeService": "fastapi-sample",
        "environments": [
            {
                "name": "production",
                "url": "https://fastapi-sample.fastapicloud.dev",
                "external": False,
                "cloudflareTunnel": False,
            },
        ],
    }
    with pytest.raises(ValidationError, match="environments"):
        _catalog(service)
