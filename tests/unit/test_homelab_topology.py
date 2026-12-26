"""Contract tests for the declared homelab service topology."""

import json

import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from starlette.testclient import TestClient

from nabla.api import homelab_topology
from nabla.api.health_routes import register_health_routes
from nabla.api.homelab_topology import HOMELAB_TOPOLOGY_SNAPSHOT_PATH, HomelabTopology, project_operator_inventory, public_topology_payload
from nabla.api.site_architecture_catalog import load_catalog_snapshot


def _topology_payload() -> dict:
    return {
        "version": 1,
        "name": "test topology",
        "nodes": [
            {
                "id": "openwebui",
                "name": "Open WebUI",
                "kind": "application",
                "category": "ai",
                "presentationRole": "service",
                "criticality": "high",
                "status": "planned",
                "securityFunctions": ["identify", "protect", "detect"],
                "sourcePath": "apps/openwebui/compose.yml",
                "internalUrl": "https://openwebui.int.albandrieu.com",
                "icon": "💬",
                "lifecycle": {
                    "phase": "platform-services",
                    "priority": 40,
                    "blocksLaterWaves": False,
                },
                "monitoring": {
                    "type": "http",
                    "target": "https://openwebui.int.albandrieu.com/health",
                    "conditions": ["[STATUS] == 200"],
                },
            },
            {
                "id": "litellm",
                "name": "LiteLLM",
                "kind": "gateway",
                "category": "ai",
            },
        ],
        "relations": [
            {
                "source": "openwebui",
                "target": "litellm",
                "type": "consumesApi",
                "strength": "required",
                "evidence": ["apps/openwebui/compose.yml:OPENAI_API_BASE_URL"],
            },
        ],
    }


def test_topology_accepts_declared_relation_and_preserves_wire_aliases() -> None:
    topology = HomelabTopology.model_validate(_topology_payload())

    payload = topology.model_dump(mode="json", by_alias=True, exclude_none=True)

    assert topology.nodes[0].presentation_role == "service"
    assert topology.nodes[0].criticality == "high"
    assert topology.nodes[0].status == "planned"
    assert topology.nodes[0].security_functions == ["identify", "protect", "detect"]
    assert topology.nodes[0].source_path == "apps/openwebui/compose.yml"
    assert topology.nodes[0].internal_url == "https://openwebui.int.albandrieu.com"
    assert topology.nodes[0].icon == "💬"
    assert topology.nodes[0].monitoring is not None
    assert topology.nodes[0].monitoring.type == "http"
    assert topology.nodes[0].lifecycle is not None
    assert topology.nodes[0].lifecycle.blocks_later_waves is False
    assert payload["nodes"][0]["presentationRole"] == "service"
    assert payload["nodes"][0]["criticality"] == "high"
    assert payload["nodes"][0]["status"] == "planned"
    assert payload["nodes"][0]["securityFunctions"] == ["identify", "protect", "detect"]
    assert payload["nodes"][0]["sourcePath"] == "apps/openwebui/compose.yml"
    assert payload["nodes"][0]["internalUrl"] == "https://openwebui.int.albandrieu.com"
    assert payload["nodes"][0]["icon"] == "💬"
    assert payload["nodes"][0]["monitoring"]["type"] == "http"
    assert payload["nodes"][0]["monitoring"]["target"].endswith("/health")
    assert payload["nodes"][0]["lifecycle"]["blocksLaterWaves"] is False
    assert "securityFunctions" not in payload["nodes"][1]
    assert payload["relations"][0]["type"] == "consumesApi"


def test_topology_accepts_hosted_by_placement_relation() -> None:
    payload = _topology_payload()
    payload["nodes"].append(
        {
            "id": "docker",
            "name": "Docker",
            "kind": "container-runtime",
            "category": "infrastructure",
        },
    )
    payload["relations"].append(
        {
            "source": "openwebui",
            "target": "docker",
            "type": "hostedBy",
            "strength": "required",
            "evidence": ["apps/openwebui/compose.yml:x-nabla.runtime.containerService"],
        },
    )

    topology = HomelabTopology.model_validate(payload)
    wire = topology.model_dump(mode="json", by_alias=True, exclude_none=True)

    assert topology.relations[1].type.value == "hostedBy"
    assert wire["relations"][1]["type"] == "hostedBy"


def test_topology_endpoint_returns_validated_service_graph(monkeypatch) -> None:
    topology = HomelabTopology.model_validate(_topology_payload())

    async def fetch_topology() -> HomelabTopology:
        return topology

    monkeypatch.setattr(homelab_topology, "fetch_homelab_topology", fetch_topology)
    app = FastAPI()
    register_health_routes(app)

    response = TestClient(app).get("/api/homelab-topology")

    assert response.status_code == 200
    payload = response.json()
    assert payload["nodes"][0]["sourcePath"] == "apps/openwebui/compose.yml"
    assert payload["nodes"][0]["icon"] == "💬"
    assert payload["nodes"][0]["monitoring"]["type"] == "http"
    assert payload["relations"][0]["type"] == "consumesApi"


def test_topology_rejects_monitoring_without_target() -> None:
    payload = _topology_payload()
    payload["nodes"][0]["monitoring"] = {"type": "port"}

    with pytest.raises(ValidationError, match="monitoring requires target"):
        HomelabTopology.model_validate(payload)


def test_topology_rejects_unknown_relation_target() -> None:
    payload = _topology_payload()
    payload["relations"][0]["target"] = "missing-service"

    with pytest.raises(ValidationError, match="unknown node"):
        HomelabTopology.model_validate(payload)


def test_topology_rejects_duplicate_node_id() -> None:
    payload = _topology_payload()
    payload["nodes"].append(dict(payload["nodes"][0]))

    with pytest.raises(ValidationError, match="duplicate homelab topology node id"):
        HomelabTopology.model_validate(payload)


def test_topology_rejects_self_relation() -> None:
    payload = _topology_payload()
    payload["relations"][0]["target"] = "openwebui"

    with pytest.raises(ValidationError, match="source and target must differ"):
        HomelabTopology.model_validate(payload)


def test_topology_rejects_duplicate_security_functions() -> None:
    payload = _topology_payload()
    payload["nodes"][0]["securityFunctions"] = ["detect", "detect"]

    with pytest.raises(ValidationError, match="securityFunctions must not contain duplicates"):
        HomelabTopology.model_validate(payload)


def test_topology_accepts_named_deployment_environments() -> None:
    payload = _topology_payload()
    payload["nodes"][0]["environments"] = [
        {
            "name": "production",
            "url": "https://fastapi-sample.fastapicloud.dev",
            "external": False,
            "cloudflareTunnel": False,
        },
        {
            "name": "staging",
            "url": "https://sample.albandrieu.com",
            "external": True,
            "cloudflareTunnel": True,
        },
    ]

    topology = HomelabTopology.model_validate(payload)
    wire = topology.model_dump(mode="json", by_alias=True, exclude_none=True)

    assert wire["nodes"][0]["environments"][0]["name"] == "production"
    assert wire["nodes"][0]["environments"][1]["cloudflareTunnel"] is True


def test_public_topology_projection_removes_privileged_endpoint_evidence() -> None:
    topology = HomelabTopology.model_validate(_topology_payload())

    payload = public_topology_payload(topology)
    node = payload["nodes"][0]
    relation = payload["relations"][0]

    assert payload["projection"] == "public-sanitized"
    assert node["id"] == "openwebui"
    assert node["lifecycle"]["phase"] == "platform-services"
    assert "internalUrl" not in node
    assert "sourcePath" not in node
    assert "monitoring" not in node
    assert "environments" not in node
    assert relation["type"] == "consumesApi"
    assert "evidence" not in relation


def test_public_topology_masks_private_addresses_in_descriptions() -> None:
    payload = _topology_payload()
    payload["nodes"][0]["description"] = "VM (172.17.0.53) behind 192.168.1.1, DNS 1.1.1.1, release 1.2.3.4.5."
    payload["relations"][0]["description"] = "Runs on the workstation (172.17.0.57)."

    public = public_topology_payload(HomelabTopology.model_validate(payload))

    assert public["nodes"][0]["description"] == "VM ([LAN]) behind [LAN], DNS 1.1.1.1, release 1.2.3.4.5."
    assert public["relations"][0]["description"] == "Runs on the workstation ([LAN])."


def test_public_topology_keeps_every_declared_node_and_relation() -> None:
    """P2 1.3 : la projection n'invente ni ne perd une identité ou une relation du contrat Compose."""
    raw = json.loads(HOMELAB_TOPOLOGY_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    catalog = load_catalog_snapshot()

    public = public_topology_payload(project_operator_inventory(raw, catalog))

    def keys(rows):
        return {(row["source"], row["target"], row["type"], row["strength"]) for row in rows}

    assert public["catalogRevision"] == catalog["catalogRevision"] == raw["catalogRevision"]
    assert {node["id"] for node in public["nodes"]} == {node["id"] for node in raw["nodes"]}
    assert keys(public["relations"]) == keys(raw["relations"])
    assert "172.17." not in json.dumps(public)


def test_public_topology_keeps_environment_names_without_urls() -> None:
    payload = _topology_payload()
    payload["nodes"][0]["environments"] = [
        {
            "name": "production",
            "url": "https://private.example.test",
            "external": False,
            "cloudflareTunnel": False,
        },
        {
            "name": "staging",
            "url": "https://public.example.test",
            "external": True,
            "cloudflareTunnel": True,
        },
    ]
    topology = HomelabTopology.model_validate(payload)

    public = public_topology_payload(topology)

    assert public["nodes"][0]["environments"] == [
        {"name": "production"},
        {"name": "staging"},
    ]
    assert "private.example.test" not in str(public)
    assert "public.example.test" not in str(public)


def test_topology_accepts_canonical_talos_vm_provider_contract() -> None:
    payload = _topology_payload()
    payload["nodes"].append(
        {
            "id": "talos",
            "name": "Talos Linux",
            "kind": "kubernetes-os",
            "category": "infrastructure",
            "runtime": {
                "provider": "truenas-vm",
                "instances": ["taloscp01", "taloswk01", "taloswk02"],
            },
            "monitoring": {
                "type": "provider",
                "target": "truenas:vm.query",
                "conditions": [
                    "taloscp01=RUNNING",
                    "taloswk01=RUNNING",
                    "taloswk02=RUNNING",
                ],
            },
        },
    )

    topology = HomelabTopology.model_validate(payload)
    talos = topology.nodes[-1]

    assert talos.runtime is not None
    assert talos.runtime.provider == "truenas-vm"
    assert talos.runtime.instances == ["taloscp01", "taloswk01", "taloswk02"]
    assert talos.monitoring is not None
    assert talos.monitoring.type == "provider"


def test_packaged_topology_snapshot_matches_current_consumer_contract() -> None:
    topology = homelab_topology._load_packaged_topology()

    assert len(topology.nodes) >= 100
    assert len(topology.relations) >= 200
    assert any(node.id == "talos" for node in topology.nodes)


def test_packaged_operator_inventory_is_revision_bound() -> None:
    topology = homelab_topology._load_packaged_topology()
    catalog = homelab_topology.load_catalog_snapshot()
    assert topology.catalog_revision == catalog["catalogRevision"]
    assert topology.operator_revision is not None


def test_operator_inventory_rejects_revision_and_content_drift() -> None:
    raw = json.loads(homelab_topology.HOMELAB_TOPOLOGY_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    catalog = homelab_topology.load_catalog_snapshot()
    with pytest.raises(ValueError, match="catalog revision mismatch"):
        homelab_topology.project_operator_inventory(raw, {**catalog, "catalogRevision": "bad"})
    raw["nodes"][0]["name"] += " modified"
    with pytest.raises(ValueError, match="content revision mismatch"):
        homelab_topology.project_operator_inventory(raw, catalog)


def test_packaged_telemetry_declarations_come_from_v2_catalogue() -> None:
    capabilities = homelab_topology.telemetry_catalogue(homelab_topology._load_packaged_topology())
    assert capabilities["keycloak"]["prometheusJobs"] == ["keycloak"]
    assert capabilities["keycloak"]["gatusMonitorIds"]
    assert any(value == {"gatusMonitorIds": [], "prometheusJobs": []} for value in capabilities.values())
    assert homelab_topology.telemetry_catalogue(None) == {}
