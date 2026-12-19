"""LAN-only, redacted read of the TrueNAS FastAPI audit snapshot."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from nabla.api import audit_snapshot
from nabla.route_policy import Visibility, route_policy_for

NOW = datetime(2026, 11, 28, 8, 30, tzinfo=UTC)
LAN = ("192.168.1.42", 51000)
# Built at runtime so secret scanners do not flag a fixture.
RAW = "postgresql://" + "audit:" + "hunter2" + "@172.17.0.24:5432/db"


def _snapshot(**overrides) -> dict:
    data = {
        "schema": audit_snapshot.SCHEMA,
        "read_only": True,
        "generated_at": "2026-11-28T08:20:00Z",
        "checkout_sha": "11c5e42dd67cf9125801213509b01cc939fdc647",
        "overall": "FAIL",
        "verdict_counts": {"PASS": 4, "FAIL": 1, "UNVERIFIED": 1, "LEAK": 9},
        "checks": [
            {
                "id": "stack",
                "verdict": "FAIL",
                "exit_code": 1,
                "duration_s": 12.5,
                "details": {
                    "decision": "BLOCKED",
                    "failing_components": ["redis_tcp", RAW],
                    "verdict_counts": {"FAIL": 1},
                    "evidence": RAW,
                },
            },
            {"id": "sentry", "verdict": "UNVERIFIED", "reason": "timeout", "stderr": RAW},
            {"id": RAW, "verdict": "PASS"},
            {"id": "gatus", "verdict": "BROKEN"},
        ],
        "raw_output": RAW,
    }
    data.update(overrides)
    return data


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / "fastapi-audit-latest.json"
    path.write_text(json.dumps(_snapshot()), encoding="utf-8")
    monkeypatch.setenv("AUDIT_SNAPSHOT_FILE", str(path))
    app = FastAPI()
    audit_snapshot.register_audit_snapshot_route(app)
    return TestClient(app, base_url="http://172.17.0.24:8091", client=LAN)


def test_direct_lan_read_returns_only_the_v1_projection(client: TestClient) -> None:
    response = client.get(audit_snapshot.ROUTE)
    assert response.status_code == 200
    assert response.headers["cache-control"].startswith("no-store")
    body = response.json()
    assert "hunter2" not in response.text and "postgresql" not in response.text
    assert [c["id"] for c in body["checks"]] == ["stack", "sentry"]
    assert body["checks"][0]["details"]["failing_components"] == ["redis_tcp"]
    assert "stderr" not in body["checks"][1]
    assert body["verdict_counts"] == {"PASS": 4, "FAIL": 1, "UNVERIFIED": 1}
    assert body["overall"] == "FAIL" and "raw_output" not in body


@pytest.mark.parametrize(
    "headers",
    [
        {"cf-connecting-ip": "203.0.113.9"},
        {"x-forwarded-for": "192.168.1.42"},
        {"forwarded": "for=192.168.1.42"},
        {"host": "fastapi-sample.albandrieu.com"},
        {"host": "1.1.1.1:8091"},
    ],
)
def test_proxied_or_named_requests_get_404(client: TestClient, headers: dict) -> None:
    assert client.get(audit_snapshot.ROUTE, headers=headers).status_code == 404


def test_public_peer_and_disabled_route_get_404(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = FastAPI()
    audit_snapshot.register_audit_snapshot_route(app)
    monkeypatch.setenv("AUDIT_SNAPSHOT_FILE", str(tmp_path / "x.json"))
    public = TestClient(app, base_url="http://172.17.0.24:8091", client=("8.8.8.8", 1))
    assert public.get(audit_snapshot.ROUTE).status_code == 404
    monkeypatch.delenv("AUDIT_SNAPSHOT_FILE")
    lan = TestClient(app, base_url="http://172.17.0.24:8091", client=LAN)
    assert lan.get(audit_snapshot.ROUTE).status_code == 404


def test_missing_oversized_or_symlinked_snapshot_is_503(client: TestClient, tmp_path: Path) -> None:
    path = Path(audit_snapshot.snapshot_path())
    path.write_bytes(b"{" + b" " * audit_snapshot.MAX_BYTES + b"}")
    assert client.get(audit_snapshot.ROUTE).status_code == 503
    path.unlink()
    assert client.get(audit_snapshot.ROUTE).status_code == 503
    other = tmp_path / "other.json"
    other.write_text(json.dumps(_snapshot()), encoding="utf-8")
    path.symlink_to(other)
    assert client.get(audit_snapshot.ROUTE).status_code == 503


def test_freshness_and_schema_are_enforced() -> None:
    fresh = audit_snapshot.project_snapshot(_snapshot(), NOW)
    assert (fresh["age_seconds"], fresh["stale"]) == (600, False)
    old = audit_snapshot.project_snapshot(_snapshot(), NOW + timedelta(days=2))
    assert old["stale"] is True
    with pytest.raises(ValueError):
        audit_snapshot.project_snapshot(_snapshot(schema="other/v9"), NOW)
    with pytest.raises(ValueError):
        audit_snapshot.project_snapshot(_snapshot(read_only=False), NOW)


def test_route_is_public_candidate_for_get_only() -> None:
    assert route_policy_for(audit_snapshot.ROUTE).visibility is Visibility.PUBLIC_CANDIDATE
    assert route_policy_for(audit_snapshot.ROUTE, method="POST").visibility is Visibility.REVIEW


def test_build_revision_is_kept_only_as_a_full_sha() -> None:
    revision = "61674957a88ecccc8934eea3ae4bcc4485804128"
    checks = [
        {"id": "fastapi_version", "verdict": "PASS", "details": {"state": "1.76.2", "build_revision": revision}},
        {"id": "other", "verdict": "PASS", "details": {"build_revision": RAW}},
    ]
    projected = audit_snapshot.project_snapshot(_snapshot(checks=checks), NOW)
    assert projected["checks"][0]["details"] == {"state": "1.76.2", "build_revision": revision}
    assert "details" not in projected["checks"][1]
