"""Private OWNER projection of a derived Compose SARIF baseline.

This never ingests findings, validates a source scan, or authorizes closure.
It only exposes bounded counters from the fixed read-only private mount.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import time
from pathlib import Path
from typing import Any

SOURCE = Path("/run/nabla-ctem/sast-baseline.sarif")
REIMPORT_SOURCE = Path("/run/nabla-ctem/sast-reimport.json")
MAX_BYTES = 2 * 1024 * 1024
MAX_RESULTS = 10_000
MAX_AGE_SECONDS = 48 * 60 * 60  # File age is a warning gate, never provenance proof.
PROJECT = "AlbanAndrieu/fastapi-sample"
PROFILE = "opengrep-full-checkout-v1"
SCHEMA_URI = (
    "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/"
    "schemas/sarif-schema-2.1.0.json"
)
STATES = ("new", "unchanged", "updated", "absent")
LEVELS = ("none", "note", "warning", "error")
FINGERPRINT = "matchBasedId/v1"
GENERIC_MESSAGE = "Derived observation; consult the private source report."
HEX40 = re.compile(r"[a-f0-9]{40}\Z")
HEX64 = re.compile(r"[a-f0-9]{64}\Z")
MATCH_ID = re.compile(r"[a-f0-9]{128}_[0-9]+\Z")


def unavailable(state: str) -> dict[str, Any]:
    """Never interpret absent evidence as a clean scan or closed finding."""
    return {
        "model": "homelab-sast-evidence-v1",
        "status": state,
        "counts": None,
        "counts_by_level": None,
        "observed_current": None,
        "not_observed": None,
        "before_revision": None,
        "after_revision": None,
        "baseline_sha256": None,
        "native_report_sha256": None,
        "freshness": "UNVERIFIED",
        "coverage_verified": False,
        "provenance_verified": False,
        "import_authorized": False,
        "closure_authorized": False,
    }


def project(data: object, digest: str) -> dict[str, Any]:
    """Allowlist only safe metadata and derived counts, never SARIF contents."""
    try:
        if not isinstance(data, dict) or set(data) != {"$schema", "version", "runs"}:
            return unavailable("UNVERIFIED")
        if data["version"] != "2.1.0" or data["$schema"] != SCHEMA_URI:
            return unavailable("UNVERIFIED")
        runs = data["runs"]
        if not isinstance(runs, list) or len(runs) != 1:
            return unavailable("UNVERIFIED")
        run = runs[0]
        if not isinstance(run, dict) or set(run) != {"tool", "results", "properties"}:
            return unavailable("UNVERIFIED")
        if run["tool"] != {"driver": {"name": "Nabla SARIF baseline", "version": "1"}}:
            return unavailable("UNVERIFIED")
        properties = run["properties"]
        if not isinstance(properties, dict) or set(properties) != {"nabla"}:
            return unavailable("UNVERIFIED")
        metadata = properties["nabla"]
        fields = {
            "profile", "scanner", "scannerVersion", "repository", "rulesSha256",
            "beforeRevision", "afterRevision", "beforeReportSha256",
            "afterReportSha256", "closureAuthorized", "derivedOnly",
        }
        if not isinstance(metadata, dict) or set(metadata) != fields:
            return unavailable("UNVERIFIED")
        if (
            metadata["profile"] != PROFILE
            or metadata["scanner"] != "Opengrep"
            or metadata["repository"] != PROJECT
            or metadata["closureAuthorized"] is not False
            or metadata["derivedOnly"] is not True
            or not isinstance(metadata["scannerVersion"], str)
            or re.fullmatch(r"[0-9A-Za-z.+-]{1,80}", metadata["scannerVersion"]) is None
        ):
            return unavailable("UNVERIFIED")
        for field in ("beforeRevision", "afterRevision"):
            if not isinstance(metadata[field], str) or not HEX40.fullmatch(metadata[field]):
                return unavailable("UNVERIFIED")
        for field in ("beforeReportSha256", "afterReportSha256", "rulesSha256"):
            if not isinstance(metadata[field], str) or not HEX64.fullmatch(metadata[field]):
                return unavailable("UNVERIFIED")
        results = run["results"]
        if not isinstance(results, list) or len(results) > MAX_RESULTS:
            return unavailable("UNVERIFIED")
        if not isinstance(digest, str) or not HEX64.fullmatch(digest):
            return unavailable("UNVERIFIED")
        counts = dict.fromkeys(STATES, 0)
        counts_by_level = {level: dict.fromkeys(STATES, 0) for level in LEVELS}
        seen: set[tuple[str, str]] = set()
        for finding in results:
            if not isinstance(finding, dict) or set(finding) != {
                "ruleId", "fingerprints", "message", "level", "baselineState",
            }:
                return unavailable("UNVERIFIED")
            rule = finding["ruleId"]
            fingerprints = finding["fingerprints"]
            if (
                not isinstance(rule, str) or not 0 < len(rule) <= 512
                or not isinstance(fingerprints, dict)
                or set(fingerprints) != {FINGERPRINT}
                or not isinstance(fingerprints[FINGERPRINT], str)
                or MATCH_ID.fullmatch(fingerprints[FINGERPRINT]) is None
                or finding["message"] != {"text": GENERIC_MESSAGE}
                or finding["level"] not in LEVELS
                or finding["baselineState"] not in STATES
            ):
                return unavailable("UNVERIFIED")
            key = (rule, fingerprints[FINGERPRINT])
            if key in seen:
                return unavailable("UNVERIFIED")
            seen.add(key)
            counts[finding["baselineState"]] += 1
            counts_by_level[finding["level"]][finding["baselineState"]] += 1
        return {
            **unavailable("OBSERVATION_ONLY"),
            "counts": counts,
            "counts_by_level": counts_by_level,
            "observed_current": counts["new"] + counts["unchanged"] + counts["updated"],
            "not_observed": counts["absent"],
            "before_revision": metadata["beforeRevision"],
            "after_revision": metadata["afterRevision"],
            "baseline_sha256": digest,
            "native_report_sha256": metadata["afterReportSha256"],
        }
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return unavailable("UNVERIFIED")


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate key")
        value[key] = item
    return value


def _reject_constant(_value: str) -> None:
    raise ValueError("nonfinite JSON value")


class StaleEvidenceError(ValueError):
    """File age exceeded the local evidence gate."""


def _enabled(enabled: bool | None) -> bool:
    return (os.environ.get("HOMELAB_SAST_EVIDENCE_ENABLED") == "true"
            if enabled is None else enabled is True)


def _read_private_json(path: Path, limit: int) -> tuple[Any, str]:
    """Read bounded private evidence shared by both SAST projections."""
    if not path.is_absolute() or path.parent.is_symlink() or path.parent.resolve() != path.parent:
        raise ValueError("noncanonical path")
    if path.parent.stat().st_mode & 0o022:
        raise ValueError("unsafe parent")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_mode & 0o077
            or info.st_uid not in {0, os.geteuid()}
            or info.st_nlink != 1
            or not 0 < info.st_size <= limit
        ):
            raise ValueError("unsafe evidence file")
        age_seconds = time.time() - info.st_mtime
        if age_seconds < -300:
            raise ValueError("future evidence")
        if age_seconds > MAX_AGE_SECONDS:
            raise StaleEvidenceError
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        # Reject in-place rewrites during the read, including equal-size edits.
        identity = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_uid",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        if len(raw) != info.st_size or any(
            getattr(info, key) != getattr(after, key) for key in identity
        ):
            raise ValueError("evidence changed during read")
        # A file bind may be atomically replaced while its old FD remains
        # readable. Do not silently return data from a detached inode.
        try:
            visible = path.lstat()
        except FileNotFoundError as exc:
            raise ValueError("evidence disappeared during read") from exc
        if (
            not stat.S_ISREG(visible.st_mode)
            or (visible.st_dev, visible.st_ino) != (info.st_dev, info.st_ino)
        ):
            raise ValueError("evidence replaced during read")
    return json.loads(raw, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant), hashlib.sha256(raw).hexdigest()


def read_sast_evidence(path: Path = SOURCE, *, enabled: bool | None = None) -> dict[str, Any]:
    """Fail closed until the read-only projection is explicitly enabled."""
    if not _enabled(enabled):
        return unavailable("NOT_RUN")
    try:
        data, digest = _read_private_json(path, MAX_BYTES)
        return project(data, digest)
    except FileNotFoundError:
        return unavailable("NOT_RUN")
    except StaleEvidenceError:
        return unavailable("STALE_OR_MISSING_REPORT")
    except (OSError, ValueError, UnicodeError, RecursionError):
        return unavailable("UNVERIFIED")


def reimport_unavailable(state: str) -> dict[str, Any]:
    return {
        "model": "homelab-sast-reimport-v1",
        "status": state,
        "revision": None,
        "catalogRevision": None,
        "report_sha256": None,
        "test_id": None,
        "import_id": None,
        "action_counts": None,
        "freshness": "UNVERIFIED",
        "runtime_verified": False,
        "provenance_verified": False,
        "closure_authorized": False,
        "retry_authorized": False,
    }


def project_reimport(data: object) -> dict[str, Any]:
    """Project the offline Compose receipt, never claim actual import or closure."""
    fields = {
        "model", "project", "entityRef", "catalogRevision", "revision",
        "report_sha256", "request_key", "test_id", "import_id", "action_counts",
        "runtime_verified", "provenance_verified", "closure_authorized",
        "retry_authorized", "state",
    }
    try:
        if not isinstance(data, dict) or set(data) != fields:
            return reimport_unavailable("UNVERIFIED")
        if (
            data["model"] != "nabla-sast-reimport-v1"
            or data["project"] != PROJECT
            or data["entityRef"] != "component:default/fastapi-sample"
            or not isinstance(data["catalogRevision"], str)
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", data["catalogRevision"])
            or not isinstance(data["revision"], str)
            or not HEX40.fullmatch(data["revision"])
            or any(not isinstance(data[k], str) or not HEX64.fullmatch(data[k])
                   for k in ("report_sha256", "request_key"))
            or any(data[k] is not False for k in ("runtime_verified", "provenance_verified",
                                                  "closure_authorized", "retry_authorized"))
        ):
            return reimport_unavailable("UNVERIFIED")
        test_id, import_id = data["test_id"], data["import_id"]
        if type(test_id) is not int or not 0 < test_id <= 2**63 - 1:
            return reimport_unavailable("UNVERIFIED")
        if import_id is not None and (type(import_id) is not int or not 0 < import_id <= 2**63 - 1):
            return reimport_unavailable("UNVERIFIED")
        state, counts = data["state"], data["action_counts"]
        if state == "RECONCILE_REQUIRED":
            if counts is not None:
                return reimport_unavailable("UNVERIFIED")
        elif state in ("PROCESSED_OBSERVED_UNVERIFIED", "POLICY_VIOLATION_REVIEW_REQUIRED"):
            if (
                import_id is None
                or not isinstance(counts, dict)
                or set(counts) != {"new", "closed", "reactivated", "untouched"}
                or any(type(n) is not int or not 0 <= n <= MAX_RESULTS for n in counts.values())
                or sum(counts.values()) > MAX_RESULTS
                or (state == "PROCESSED_OBSERVED_UNVERIFIED" and counts["closed"] != 0)
            ):
                return reimport_unavailable("UNVERIFIED")
        else:
            return reimport_unavailable("UNVERIFIED")
        return {
            **reimport_unavailable(state),
            "revision": data["revision"],
            "catalogRevision": data["catalogRevision"],
            "report_sha256": data["report_sha256"],
            "test_id": test_id,
            "import_id": import_id,
            "action_counts": counts,
        }
    except (KeyError, TypeError, ValueError, RecursionError):
        return reimport_unavailable("UNVERIFIED")


def read_sast_reimport_evidence(
    path: Path = REIMPORT_SOURCE, *, enabled: bool | None = None
) -> dict[str, Any]:
    """Read optional receipt; independently unavailable rather than a zero count."""
    if not _enabled(enabled):
        return reimport_unavailable("NOT_RUN")
    try:
        data, _digest = _read_private_json(path, 8192)
        return project_reimport(data)
    except FileNotFoundError:
        return reimport_unavailable("NOT_RUN")
    except StaleEvidenceError:
        return reimport_unavailable("STALE_OR_MISSING_REPORT")
    except (OSError, ValueError, UnicodeError, RecursionError):
        return reimport_unavailable("UNVERIFIED")



def correlate_sast_evidence(
    baseline: dict[str, Any], receipt: dict[str, Any]
) -> dict[str, Any]:
    """Cross-check two separately validated projections; never attest runtime.

    Even two matching *declared* SHAs do not establish scanner completeness,
    DefectDojo authenticity, import idempotence or permission to close findings.
    """
    result = {
        "model": "homelab-sast-correlation-v1",
        "status": "UNVERIFIED",
        "revision_match": False,
        "report_match": False,
        "provenance_verified": False,
        "runtime_verified": False,
        "import_authorized": False,
        "closure_authorized": False,
    }
    baseline_state = baseline.get("status")
    receipt_state = receipt.get("status")
    if receipt_state == "POLICY_VIOLATION_REVIEW_REQUIRED":
        result["status"] = "POLICY_REVIEW_REQUIRED"
    elif receipt_state == "RECONCILE_REQUIRED":
        result["status"] = "RECONCILE_REQUIRED"
    elif "UNVERIFIED" in (baseline_state, receipt_state):
        result["status"] = "UNVERIFIED"
    elif "NOT_RUN" in (baseline_state, receipt_state):
        result["status"] = "NOT_RUN"
    elif "STALE_OR_MISSING_REPORT" in (baseline_state, receipt_state):
        result["status"] = "STALE_OR_MISSING_REPORT"
    elif (
        baseline_state == "OBSERVATION_ONLY"
        and receipt_state == "PROCESSED_OBSERVED_UNVERIFIED"
    ):
        revision = baseline.get("after_revision")
        report = baseline.get("native_report_sha256")
        if (
            isinstance(revision, str)
            and HEX40.fullmatch(revision)
            and isinstance(report, str)
            and HEX64.fullmatch(report)
            and isinstance(receipt.get("revision"), str)
            and isinstance(receipt.get("report_sha256"), str)
        ):
            result["revision_match"] = revision == receipt["revision"]
            result["report_match"] = report == receipt["report_sha256"]
            result["status"] = (
                "CORRELATED_UNVERIFIED"
                if result["revision_match"] and result["report_match"]
                else "MISMATCH"
            )
    return result
