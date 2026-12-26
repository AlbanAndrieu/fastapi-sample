"""OWNER-only minimal projection of Compose's private CTEM evidence.

The fixed file is opt-in via a read-only mount. No scan, raw evidence, URL,
network request or live compliance attestation is ever returned.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import re
from pathlib import Path
from typing import Any

from nabla.api.private_evidence_file import read_private_json

SOURCE = Path("/run/nabla-ctem/ctem-status.json")
MAX_BYTES = 256_000
SEGMENTS = {
    ("ssh-audit", "lan-ssh"),
    ("ssh-audit", "wan-ssh"),
    ("ssh-key-inventory", "workstation"),
    ("ssh-key-inventory", "host-public-keys"),
    ("pqcscan-ssh", "lan-ssh"),
    ("pqcscan-ssh", "wan-ssh"),
    ("pqcscan-tls", "wan-edge"),
    ("pqcscan-tls", "lan-ingress"),
    ("pqcscan-tls", "origin"),
    ("cbomkit-theia", "image"),
    ("cbomkit-theia", "directory"),
    ("testssl", "wan-edge"),
}
COVERAGE = {
    "INVALID_EVIDENCE",
    "CATALOG_DRIFT",
    "ENTITY_UNBOUND",
    "INCOMPLETE",
    "STALE_OR_MISSING_REPORT",
    "STAGED_NOT_VALIDATED",
    "NOT_RUN",
    "OBSERVED_NOT_CERTIFIED",
    "UNVERIFIED",
}
CI_IDS = {"compose-precommit", "fastapi-quality", "alban-quality", "bababou-quality"}
CI_STATUS = {"CI_SUCCESS", "CI_FAILED", "INCOMPLETE", "NOT_RUN", "UNVERIFIED"}
POLICY_GROUPS = {
    "UNKNOWN_REVIEW",
    "KEY_BELOW_TARGET",
    "LEGACY_REVIEW",
    "MODE_REVIEW",
    "PQ_MARGIN_REVIEW",
    "CLASSICAL_MIGRATION",
    "MAC_CONTEXT_REVIEW",
    "HASH_CONTEXT_REVIEW",
    "HYBRID_OTHER_REVIEW",
    "MODERN_INVENTORY",
    "FIPS203_HYBRID_OFFER",
    "FIPS203_ALGORITHM_INVENTORY",
    "FIPS204_ALGORITHM_INVENTORY",
}
SCAN_IDS = {"defectdojo", "tls", "ssh", "compose-trivy", "fastapi-trivy", "fastapi-zap"}
TLS_GROUPS = {"REVIEW_LEGACY_PROTOCOL", "NO_LEGACY_PROTOCOL_INDICATED", "UNKNOWN"}


def project_counts(value: object, allowed: set[str]) -> dict[str, int] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or any(key not in allowed or type(count) is not int or not 0 <= count <= 102_400_000 for key, count in value.items()):
        raise ValueError("invalid policy counters")
    return value


def unavailable(status: str) -> dict[str, Any]:
    """No synthetic zero findings or success on unavailability."""
    return {
        "model": "homelab-crypto-evidence",
        "status": status,
        "observed_at": None,
        "segments": [],
        "ci": [],
        "scan_findings": {},
        "inventory_policy_counts": None,
        "incomplete_review_counts": None,
        "external_tls_policy_counts": None,
        "compliance_verified": False,
        "enforcement_verified": False,
    }


def project_controls(controls: list[dict[str, Any]], now: datetime) -> tuple[dict[str, Any], dict[str, Any]]:
    """Pick only verified counts and allowlisted CI rows."""
    ci = {}
    findings = {}
    for row in controls:
        identity = row["id"]
        verified = row.get("scan_validated") is True
        if row.get("findings_verified") is True:
            try:
                stamp = datetime.fromisoformat(row["findings_observed_at"])
                verified = stamp.tzinfo is not None and timedelta(0) <= now - stamp <= timedelta(hours=24)
            except (TypeError, KeyError, ValueError):
                verified = False
        if identity in SCAN_IDS and verified and row.get("freshness") == "FRESH":
            counts = project_counts(row.get("findings"), {"critical", "high"})
            if counts is not None and set(counts) == {"critical", "high"}:
                if identity in findings:
                    raise ValueError("duplicate or invalid control evidence")
                findings[identity] = counts
        if identity not in CI_IDS:
            continue
        if identity in ci or row["execution"] not in CI_STATUS:
            raise ValueError("duplicate or invalid control evidence")
        freshness = row.get("freshness")
        run_id = row.get("run_id")
        head_sha = row.get("head_sha")
        ci[identity] = {
            "id": identity,
            "execution": row["execution"],
            "freshness": freshness if freshness in {"FRESH", "STALE"} else "UNVERIFIED",
            "run_id": run_id if type(run_id) is int and run_id > 0 else None,
            "head_sha": head_sha if isinstance(head_sha, str) and re.fullmatch(r"[a-f0-9]{40}", head_sha) else None,
        }
    return ci, findings


def project(data: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Reject unknown segments and never copy arbitrary source fields."""
    if data.get("schema_version") != 1 or not isinstance(data.get("crypto"), dict):
        return unavailable("UNVERIFIED")
    try:
        stamp = datetime.fromisoformat(data["generated_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or not timedelta(0) <= now - stamp <= timedelta(hours=24):
            return unavailable("STALE_OR_MISSING_REPORT")
        source = data["crypto"]
        if source.get("enforcement_verified") is not False or source.get("compliance_verified") is not False:
            return unavailable("UNVERIFIED")
        if not isinstance(source["segments"], list) or len(source["segments"]) != len(SEGMENTS):
            return unavailable("UNVERIFIED")
        segments = {}
        tls_counts = None
        for row in source["segments"]:
            key = (row["id"], row["segment"])
            if key not in SEGMENTS or key in segments or row["coverage"] not in COVERAGE:
                return unavailable("UNVERIFIED")
            segments[key] = {"id": key[0], "segment": key[1], "coverage": row["coverage"]}
            if key == ("testssl", "wan-edge") and row["coverage"] == "OBSERVED_NOT_CERTIFIED":
                tls_counts = project_counts(row.get("policy_counts"), TLS_GROUPS)
        controls = data["controls"]
        if not isinstance(controls, list) or len(controls) > 80:
            return unavailable("UNVERIFIED")
        ci, findings = project_controls(controls, now)
        return {
            **unavailable("REPORT_AVAILABLE"),
            "observed_at": stamp.isoformat(),
            "scan_findings": findings,
            "inventory_policy_counts": project_counts(source.get("inventory_policy_counts"), POLICY_GROUPS),
            "incomplete_review_counts": project_counts(source.get("incomplete_review_counts"), {"LEGACY_REVIEW", "MODE_REVIEW", "UNKNOWN_REVIEW"}),
            "external_tls_policy_counts": tls_counts,
            "segments": [segments[key] for key in sorted(SEGMENTS)],
            "ci": [ci.get(key, {"id": key, "execution": "NOT_RUN", "freshness": "UNVERIFIED", "run_id": None, "head_sha": None}) for key in sorted(CI_IDS)],
        }
    except (AttributeError, KeyError, TypeError, ValueError):
        return unavailable("UNVERIFIED")


def read_crypto_evidence(path: Path = SOURCE) -> dict[str, Any]:
    """Project a private bounded report; no source claims or network requests."""
    try:
        # The producer's generated_at field remains the 24h crypto freshness
        # gate. File mtime is not a trusted scan timestamp.
        data, _digest = read_private_json(path, MAX_BYTES)
        if not isinstance(data, dict):
            return unavailable("UNVERIFIED")
        return project(data, datetime.now(timezone.utc))
    except FileNotFoundError:
        return unavailable("NOT_RUN")
    except (OSError, ValueError, UnicodeError, RecursionError):
        return unavailable("UNVERIFIED")
