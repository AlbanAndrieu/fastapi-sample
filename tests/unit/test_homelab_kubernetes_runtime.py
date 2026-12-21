"""Fournisseur runtime ``kubernetes`` : accepté, jamais réconcilié avec TrueNAS."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from nabla.api.homelab_declared import DeclaredService, RuntimeBinding
from nabla.api.homelab_runtime import TrueNASRuntimeSnapshot, _reconcile_declared
from nabla.api.homelab_topology import HomelabTopologyRuntime


def _keycloak() -> DeclaredService:
    return DeclaredService.model_validate(
        {
            "id": "keycloak",
            "name": "Keycloak",
            "kind": "identity-provider",
            "category": "security",
            "sourcePath": "apps/keycloak/compose.yml",
            "runtime": {"provider": "kubernetes", "namespace": "keycloak", "workload": "keycloak"},
        },
    )


def test_kubernetes_service_is_not_observed_by_truenas() -> None:
    snapshot = TrueNASRuntimeSnapshot(observed_at="2026-12-21T00:00:00Z", configured=True, reachable=True)

    payload, matched = _reconcile_declared(_keycloak(), snapshot)

    # Un workload Talos absent de app.query n'est ni declared_only ni DOWN.
    assert payload["reconciliation"] == "not_observed"
    assert payload["runtimeBinding"] == {"provider": "kubernetes", "namespace": "keycloak", "workload": "keycloak"}
    assert matched == set()


def test_kubernetes_binding_requires_namespace_and_workload() -> None:
    with pytest.raises(ValidationError, match="namespace and workload"):
        RuntimeBinding(provider="kubernetes", namespace="keycloak")


def test_topology_runtime_accepts_kubernetes_and_rejects_unknown_provider() -> None:
    runtime = HomelabTopologyRuntime(provider="kubernetes", namespace="keycloak", workload="keycloak")
    assert runtime.provider == "kubernetes"
    with pytest.raises(ValidationError):
        HomelabTopologyRuntime(provider="nomad")
