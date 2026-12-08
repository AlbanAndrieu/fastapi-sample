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


def read_sast_evidence(
    path: Path = SOURCE, *, enabled: bool | None = None
) -> dict[str, Any]:
    """Fail closed until the read-only projection is explicitly enabled.

    enabled=True is for controlled internal calls and isolated tests.
    Production routes never supply the override: the environment flag must
    equal the literal string "true"; all other values are disabled.
    """
    if enabled is None:
        enabled = os.environ.get("HOMELAB_SAST_EVIDENCE_ENABLED") == "true"
    if enabled is not True:
        return unavailable("NOT_RUN")
    try:
        if not path.is_absolute() or path.parent.is_symlink() or path.parent.resolve() != path.parent:
            return unavailable("UNVERIFIED")
        if path.parent.stat().st_mode & 0o022:
            return unavailable("UNVERIFIED")
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_mode & 0o077
                or info.st_uid not in {0, os.geteuid()}
                or not 0 < info.st_size <= MAX_BYTES
            ):
                return unavailable("UNVERIFIED")
            age_seconds = time.time() - info.st_mtime
            if age_seconds < -300:
                return unavailable("UNVERIFIED")
            if age_seconds > MAX_AGE_SECONDS:
                return unavailable("STALE_OR_MISSING_REPORT")
            raw = stream.read(MAX_BYTES + 1)
            if len(raw) != info.st_size:
                return unavailable("UNVERIFIED")
        return project(json.loads(raw, object_pairs_hook=_unique_pairs), hashlib.sha256(raw).hexdigest())
    except FileNotFoundError:
        return unavailable("NOT_RUN")
    except (OSError, ValueError, UnicodeError, RecursionError):
        return unavailable("UNVERIFIED")
