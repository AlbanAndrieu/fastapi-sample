"""Private Deception Lab receipt: contract v1 of nabla-compose, no lab and no network."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from nabla import access_control
from nabla.api import deception_evidence, health_routes
from nabla.api.deception_evidence import MAX_AGE, project, read_receipt
from nabla.api.site_architecture_catalog import SiteCatalogV2Unavailable

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
RUN_ID = "lab-20261224T100000Z-0a1b2c3d"
REVISION = "sha256:" + "c" * 64
ENTITY = "component:default/openclaw"
PATH = "/api/homelab/deception-evidence"


def receipt() -> dict[str, Any]:
    event = {"sensor": "suricata", "action": "egress-attempt", "verdict": "blocked", "firstSeen": "2026-12-24T10:05:00Z"}
    return sealed(
        {
            "schemaVersion": 1,
            "status": "QUALIFIED",
            "importedAt": "2026-12-24T11:00:00Z",
            "evidence": {
                "schemaVersion": 1,
                "scope": "synthetic-lab",
                "runId": RUN_ID,
                "entityRef": ENTITY,
                "catalogRevision": REVISION,
                "producer": {"repository": "ansible-workstation", "revision": "a" * 40, "sourceSha256": "b" * 64},
                "startedAt": "2026-12-24T10:00:00Z",
                "stoppedAt": "2026-12-24T10:30:00Z",
                "controls": {"cleanWitness": "passed", "networkIsolation": "passed", "snapshotRestored": "passed"},
                "sensors": [{"name": "suricata", "records": 9, "dropped": 0}],
                "events": [
                    {**event, "count": 2, "technique": "T1048", "artifactSha256": "d" * 64},
                    {**event, "count": 3, "technique": "T1048", "artifactSha256": "e" * 64},
                ],
            },
        },
    )


def sealed(document: dict[str, Any]) -> dict[str, Any]:
    """Recompute the digest, as an importer would, so that only the tested rule can refuse."""
    canonical = json.dumps(document["evidence"], sort_keys=True, separators=(",", ":"))
    return {**document, "evidenceSha256": hashlib.sha256(canonical.encode()).hexdigest()}


def write(store: Path, document: object, name: str = f"{RUN_ID}.json") -> Path:
    path = store / name
    path.write_text(document if isinstance(document, str) else json.dumps(document), encoding="utf-8")
    path.chmod(0o600)
    return path


def test_projection_aggregates_without_artifact_or_acceptance(tmp_path: Path) -> None:
    write(tmp_path, receipt())
    stored = read_receipt(tmp_path, NOW)
    assert not isinstance(stored, str)

    result = project(stored, REVISION, {ENTITY}, NOW)

    assert result["status"] == "QUALIFIED"
    assert result["events"] == [
        {"sensor": "suricata", "action": "egress-attempt", "verdict": "blocked", "technique": "T1048", "count": 5},
    ]
    assert result["run"]["runId"] == RUN_ID
    assert result["acceptance_verified"] is False
    assert result["activation_supported"] is False
    assert "d" * 64 not in json.dumps(result)  # artifact digests stay private
    assert "b" * 64 not in json.dumps(result)


@pytest.mark.parametrize(
    ("revision", "refs", "now", "status"),
    [
        (None, set(), NOW, "CATALOG_UNAVAILABLE"),
        ("sha256:" + "f" * 64, {ENTITY}, NOW, "CATALOG_DRIFT"),
        (REVISION, {"component:default/other"}, NOW, "UNKNOWN_ENTITY"),
        (REVISION, {ENTITY}, NOW + MAX_AGE, "STALE"),
    ],
)
def test_inapplicable_receipt_keeps_provenance_but_no_result(
    tmp_path: Path,
    revision: str | None,
    refs: set[str],
    now: datetime,
    status: str,
) -> None:
    write(tmp_path, receipt())
    stored = read_receipt(tmp_path, NOW)
    assert not isinstance(stored, str)

    result = project(stored, revision, refs, now)

    assert result["status"] == status
    assert result["run"]["catalogRevision"] == REVISION
    assert (result["controls"], result["sensors"], result["events"]) == (None, None, None)


def test_absent_store_or_receipt_is_not_run(tmp_path: Path) -> None:
    assert read_receipt(tmp_path / "missing", NOW) == "NOT_RUN"
    write(tmp_path, receipt(), ".import-partial")
    write(tmp_path, receipt(), "notes.json")
    assert read_receipt(tmp_path, NOW) == "NOT_RUN"


def test_invalid_latest_receipt_is_never_hidden_by_an_older_one(tmp_path: Path) -> None:
    write(tmp_path, receipt())
    write(tmp_path, "{}", "lab-20261225T100000Z-0a1b2c3d.json")

    assert read_receipt(tmp_path, NOW) == "UNVERIFIED"


def test_receipt_must_be_private_and_regular(tmp_path: Path) -> None:
    path = write(tmp_path, receipt())
    path.chmod(0o644)
    assert read_receipt(tmp_path, NOW) == "UNVERIFIED"
    path.chmod(0o600)
    path.rename(tmp_path / "real")
    path.symlink_to(tmp_path / "real")
    assert read_receipt(tmp_path, NOW) == "UNVERIFIED"


def _event(**change: object) -> Callable[[dict], None]:
    return lambda document: document["evidence"]["events"][0].update(change)


def _evidence(**change: object) -> Callable[[dict], None]:
    return lambda document: document["evidence"].update(change)


@pytest.mark.parametrize(
    "change",
    [
        # Raw or unknown data cannot be expressed.
        _event(payload="GET /secret"),
        _event(sensor="203.0.113.7"),
        _event(technique="T1048\n"),
        _event(technique=None),
        _evidence(prompt="raw prompt"),
        _evidence(scope="production"),
        _evidence(schemaVersion=True),
        _evidence(producer={"repository": "ansible-workstation"}),
        # Consistency checked by the importer, and again here.
        _event(count=True),
        _event(count=9),
        _event(sensor="auditd"),
        _event(firstSeen="2026-12-24T09:00:00Z"),
        _event(firstSeen="2026-13-24T10:05:00Z"),
        _event(artifactSha256="e" * 64),
        _evidence(stoppedAt="2026-12-25T10:30:00Z"),
        _evidence(startedAt="2026-12-22T10:00:00Z"),
        # The stored status is a claim, not a proof.
        _evidence(sensors=[{"name": "suricata", "records": 9, "dropped": None}]),
        _evidence(controls={"cleanWitness": "not_run", "networkIsolation": "passed", "snapshotRestored": "passed"}),
        lambda document: document.update(status="ACCEPTED"),
        lambda document: document.update(importedAt="2026-12-25T11:00:00Z"),
    ],
)
def test_raw_or_inconsistent_receipt_is_refused(tmp_path: Path, change: Callable[[dict], None]) -> None:
    document = receipt()
    change(document)
    write(tmp_path, sealed(document))

    assert read_receipt(tmp_path, NOW) == "UNVERIFIED"


def test_altered_digest_name_or_json_is_refused(tmp_path: Path) -> None:
    write(tmp_path, {**receipt(), "evidenceSha256": "0" * 64})
    assert read_receipt(tmp_path, NOW) == "UNVERIFIED"
    write(tmp_path, json.dumps(receipt()).replace('"schemaVersion": 1', '"schemaVersion": 1, "schemaVersion": 1', 1))
    assert read_receipt(tmp_path, NOW) == "UNVERIFIED"
    write(tmp_path, receipt(), "lab-20261224T110000Z-0a1b2c3d.json")
    assert read_receipt(tmp_path, NOW) == "UNVERIFIED"


@pytest.fixture
def owner(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SimpleNamespace:
    """The real access middleware in front of the route, with a controllable OWNER session."""
    settings = SimpleNamespace(
        diagnostics_access_key=SecretStr("unit-only-secret-do-not-share"),
        admin_access_key=None,
        mcp_ops_key=None,
        metrics_scrape_key=None,
        ops_route_policy_strict=True,
        homelab_trusted_cidrs="",
        homelab_trusted_proxy_cidrs="",
        homelab_owner_remote_access_enabled=False,
    )
    state = SimpleNamespace(session=False, reads=0, store=tmp_path)
    read = deception_evidence.read_receipt

    def counted() -> object:
        state.reads += 1
        return read(tmp_path, NOW)

    monkeypatch.setattr(access_control, "get_settings", lambda: settings)
    monkeypatch.setattr(health_routes, "get_settings", lambda: settings)
    monkeypatch.setattr(health_routes, "owner_ui_authenticated", lambda *_: state.session)
    monkeypatch.setattr(deception_evidence, "read_receipt", counted)
    app = FastAPI()
    app.middleware("http")(access_control.operations_access_middleware)
    health_routes.register_health_routes(app)
    assert PATH not in app.openapi()["paths"]
    state.client = TestClient(app, client=("198.51.100.9", 40000))
    state.key = {"X-Diagnostics-Key": "unit-only-secret-do-not-share"}
    return state


def test_route_refuses_before_reading_the_receipt(owner: SimpleNamespace) -> None:
    write(owner.store, receipt())

    anonymous = owner.client.get(PATH)
    machine = owner.client.get(PATH, headers=owner.key)

    assert (anonymous.status_code, machine.status_code) == (401, 403)
    assert "no-store" in machine.headers["cache-control"]
    assert RUN_ID not in anonymous.text + machine.text
    assert owner.reads == 0


def test_route_joins_the_current_catalogue(owner: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    owner.session = True

    async def unreachable() -> None:
        raise SiteCatalogV2Unavailable("offline")

    async def catalog() -> SimpleNamespace:
        return SimpleNamespace(catalogRevision="sha256:" + "f" * 64, entities=[SimpleNamespace(entityRef=ENTITY)])

    monkeypatch.setattr(health_routes, "fetch_site_catalog_v2", unreachable)
    assert owner.client.get(PATH, headers=owner.key).json()["status"] == "NOT_RUN"

    write(owner.store, receipt())
    response = owner.client.get(PATH, headers=owner.key)
    assert response.json()["status"] == "CATALOG_UNAVAILABLE"
    assert "no-store" in response.headers["cache-control"]

    monkeypatch.setattr(health_routes, "fetch_site_catalog_v2", catalog)
    assert owner.client.get(PATH, headers=owner.key).json()["status"] == "CATALOG_DRIFT"


def test_receipt_age_limit_is_seven_days() -> None:
    assert timedelta(days=7) == MAX_AGE
