"""Runtime binding projection of the revision-verified Backstage v2 catalog."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from nabla.api.site_architecture_catalog import fetch_catalog_v2_source

_CATALOG_SOURCE = "Backstage v2 entities"
_CACHE_TTL_SEC = 300.0
_VALIDATION_LOG_SAMPLE = 6
_CATALOG_REVISION_PATTERN = r"^(?:unavailable|sha256:[0-9a-f]{64})$"
_log = logging.getLogger(__name__)
_cache_lock = asyncio.Lock()


class RuntimeBinding(BaseModel):
    """Explicit link between a declared service and its runtime provider."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    provider: Literal["truenas-app", "truenas-vm", "kubernetes", "logical", "external", "host"]
    app_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("appId", "app_id"),
        serialization_alias="appId",
    )
    container_service: str | None = Field(
        default=None,
        validation_alias=AliasChoices("containerService", "container_service"),
        serialization_alias="containerService",
    )
    networks: list[str] | None = Field(default=None, min_length=1)
    # Kubernetes workloads (Talos cluster) are never observed by TrueNAS app.query.
    namespace: str | None = Field(default=None, min_length=1)
    workload: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def require_runtime_identity(self) -> RuntimeBinding:
        """Keep runtime identity and generated network membership deterministic."""
        if self.provider == "truenas-app" and not (self.app_id or self.container_service):
            raise ValueError("truenas-app runtime requires appId or containerService")
        if self.provider == "kubernetes" and not (self.namespace and self.workload):
            raise ValueError("kubernetes runtime requires namespace and workload")
        if self.networks is not None and len(self.networks) != len(set(self.networks)):
            raise ValueError("runtime.networks must not contain duplicates")
        return self


class DeclaredService(BaseModel):
    """One code-owned service declaration from nabla-compose."""

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    service_id: str = Field(
        min_length=1,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
        validation_alias=AliasChoices("id", "serviceId", "service_id"),
        serialization_alias="id",
    )
    name: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    category: str = Field(min_length=1)
    source_path: str = Field(
        min_length=1,
        validation_alias=AliasChoices("sourcePath", "source_path"),
        serialization_alias="sourcePath",
    )
    compose_service: str | None = Field(
        default=None,
        min_length=1,
        validation_alias=AliasChoices("composeService", "compose_service"),
        serialization_alias="composeService",
    )
    # Compose `profiles:` of the service: it starts only on demand, so its absence is not drift.
    compose_profiles: tuple[Annotated[str, Field(min_length=1)], ...] | None = Field(
        default=None,
        min_length=1,
        validation_alias=AliasChoices("composeProfiles", "compose_profiles"),
        serialization_alias="composeProfiles",
    )
    presentation_role: Literal["service", "core", "support"] | None = Field(
        default=None,
        validation_alias=AliasChoices("presentationRole", "presentation_role"),
        serialization_alias="presentationRole",
    )
    criticality: Literal["critical", "high", "medium", "low"] | None = None
    status: Literal["active", "planned", "disabled", "retired"] | None = None
    security_functions: (
        list[
            Literal[
                "govern",
                "identify",
                "protect",
                "detect",
                "respond",
                "recover",
            ]
        ]
        | None
    ) = Field(
        default=None,
        min_length=1,
        validation_alias=AliasChoices("securityFunctions", "security_functions"),
        serialization_alias="securityFunctions",
    )
    description: str | None = None
    runtime: RuntimeBinding | None = None

    @model_validator(mode="after")
    def require_unique_security_functions(self) -> DeclaredService:
        """Reject ambiguous duplicate NIST CSF function metadata."""
        if self.security_functions is not None and len(self.security_functions) != len(
            set(self.security_functions),
        ):
            raise ValueError("securityFunctions must not contain duplicates")
        if self.compose_profiles is not None and len(self.compose_profiles) != len(set(self.compose_profiles)):
            raise ValueError("composeProfiles must not contain duplicates")
        return self


class RuntimeServiceCatalogV2(BaseModel):
    """Runtime-only service bindings derived from canonical Backstage V2 entities.

    Not a copy of the retired services.json V1 schema. Operator topology and
    status reporting have independent versions and must not be conflated.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)

    schema_version: Literal[2] = Field(
        default=2,
        validation_alias=AliasChoices("schemaVersion", "schema_version"),
        serialization_alias="schemaVersion",
    )
    catalog_revision: str = Field(
        min_length=1,
        pattern=_CATALOG_REVISION_PATTERN,
        validation_alias=AliasChoices("catalogRevision", "catalog_revision"),
        serialization_alias="catalogRevision",
    )
    services: list[DeclaredService] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_unique_ids(self) -> RuntimeServiceCatalogV2:
        ids = [service.service_id for service in self.services]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate declared service id")
        return self


@dataclass(slots=True)
class _CatalogCache:
    """Mutable cache state without module-level global reassignment."""

    at: float = 0.0
    catalog: RuntimeServiceCatalogV2 | None = None
    refresh_task: asyncio.Task[RuntimeServiceCatalogV2] | None = None


_cache = _CatalogCache()


def _validation_error_summary(exc: ValidationError) -> str:
    """Keep schema-drift logs useful without dumping hundreds of Pydantic lines."""
    errors = exc.errors(include_url=False, include_input=False)
    samples = []
    for error in errors[:_VALIDATION_LOG_SAMPLE]:
        location = ".".join(str(part) for part in error.get("loc", ())) or "<root>"
        samples.append(f"{location}:{error.get('type', 'validation_error')}")
    remaining = len(errors) - len(samples)
    suffix = f" (+{remaining} more)" if remaining > 0 else ""
    return f"errors={len(errors)} sample={', '.join(samples)}{suffix}"


def _unavailable_catalog() -> RuntimeServiceCatalogV2:
    return RuntimeServiceCatalogV2.model_validate({"catalogRevision": "unavailable"})


def project_runtime_service_catalog_v2(raw: dict[str, Any]) -> RuntimeServiceCatalogV2:
    """Project explicit runtime identities from verified v2 entities.

    A Compose service name exists only when the runtime source expressly names
    it, or when containerService was declared. Do not derive it from the app
    name, infer networks, or reintroduce the legacy startup phase model.
    """
    if raw.get("schemaVersion") != 2 or raw.get("model") != "backstage":
        raise ValueError("runtime inventory requires Backstage v2")
    services: list[DeclaredService] = []
    for entity in raw["entities"]:
        binding = (entity.get("x-nabla") or {}).get("runtime")
        if binding is None:
            continue
        metadata = entity["metadata"]
        labels = metadata.get("labels") or {}
        tags = metadata.get("tags") or []
        source = binding["source"]
        source_path, separator, fragment = source.partition("#services/")
        compose_service = fragment if separator and fragment else binding.get("containerService")
        runtime = RuntimeBinding.model_validate(
            {key: binding[key] for key in ("provider", "appId", "containerService", "networks", "namespace", "workload") if key in binding},
        )
        nist_tags = {"nist-govern", "nist-identify", "nist-protect", "nist-detect", "nist-respond", "nist-recover"}
        functions = sorted({tag.removeprefix("nist-") for tag in tags if tag in nist_tags})
        services.append(
            DeclaredService(
                service_id=metadata["name"],
                name=metadata.get("title") or metadata["name"],
                kind=entity["spec"].get("type") or entity["kind"].lower(),
                category=next((tag for tag in tags if not tag.startswith("nist-")), "other"),
                source_path=source_path,
                compose_service=compose_service,
                compose_profiles=binding.get("composeProfiles"),
                runtime=runtime,
                status=labels.get("albandrieu.com/operational-state"),
                criticality=labels.get("albandrieu.com/operational-criticality"),
                security_functions=functions or None,
                description=metadata.get("description"),
            ),
        )
    return RuntimeServiceCatalogV2(catalog_revision=raw["catalogRevision"], services=services)


async def _fetch_runtime_service_catalog_v2_origin() -> RuntimeServiceCatalogV2:
    return project_runtime_service_catalog_v2(await fetch_catalog_v2_source())


async def _refresh_runtime_service_catalog_v2() -> RuntimeServiceCatalogV2:
    """Refresh the remote declaration while retaining the last known good copy."""
    try:
        catalog = await _fetch_runtime_service_catalog_v2_origin()
    except ValidationError as exc:
        _log.warning(
            "Declared service catalog schema mismatch (%s): %s",
            _CATALOG_SOURCE,
            _validation_error_summary(exc),
        )
        async with _cache_lock:
            return _cache.catalog or _unavailable_catalog()
    except Exception as exc:
        _log.warning(
            "Declared service catalog fetch failed (%s): %s: %s",
            _CATALOG_SOURCE,
            exc.__class__.__name__,
            str(exc).strip()[:240] or "no detail",
        )
        async with _cache_lock:
            return _cache.catalog or _unavailable_catalog()

    async with _cache_lock:
        _cache.catalog = catalog
        _cache.at = time.monotonic()
    return catalog


async def fetch_runtime_service_catalog_v2() -> RuntimeServiceCatalogV2:
    """Serve cached declarations immediately and refresh expired data in background."""
    async with _cache_lock:
        now = time.monotonic()
        if _cache.catalog is not None and now - _cache.at < _CACHE_TTL_SEC:
            return _cache.catalog

        if _cache.refresh_task is None or _cache.refresh_task.done():
            _cache.refresh_task = asyncio.create_task(
                _refresh_runtime_service_catalog_v2(),
                name="declared-service-catalog-refresh",
            )
        refresh_task = _cache.refresh_task
        stale_catalog = _cache.catalog

    if stale_catalog is not None:
        return stale_catalog
    return await asyncio.shield(refresh_task)
