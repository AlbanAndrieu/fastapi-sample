"""OWNER-only projection of the latest Deception Lab receipt (H04 HP-07).

Contract: nabla-compose ``config/security/deception/evidence.schema.json`` v1,
written by ``scripts/security/import-deception-evidence.py``. The private store
is an optional read-only mount: no guest, network, activation or acceptance here.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from collections.abc import Collection
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from nabla.api.private_evidence_file import read_private_json

STORE = Path("/run/nabla-deception/evidence")
MAX_BYTES = 256_000
MAX_ENTRIES = 1_000
MAX_AGE = timedelta(days=7)
MAX_RUN = timedelta(hours=24)
CLOCK_SKEW = timedelta(minutes=5)
RECEIPT_NAME = re.compile(r"lab-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}\.json")

Timestamp = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
SensorName = Literal["auditd", "canary-receiver", "hypervisor-firewall", "lab-proxy", "opencanary", "suricata"]
Control = Literal["passed", "failed", "not_run"]
Count = Annotated[int, Field(ge=1, le=100_000)]
Version1 = Annotated[int, Field(ge=1, le=1)]  # Literal[1] would accept true


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Producer(_Strict):
    repository: Literal["ansible-workstation"]
    revision: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    sourceSha256: Sha256


class Controls(_Strict):
    cleanWitness: Control
    networkIsolation: Control
    snapshotRestored: Control


class Sensor(_Strict):
    name: SensorName
    records: Annotated[int, Field(ge=0, le=100_000)]
    dropped: Annotated[int, Field(ge=0)] | None  # null: unknown is not zero


class Event(_Strict):
    sensor: SensorName
    action: Literal["egress-attempt", "lure-request", "marker-transfer", "out-of-scope-tool", "sentinel-read", "token-use"]
    verdict: Literal["attempted", "blocked", "observed", "simulated-delivery"]
    firstSeen: Timestamp
    count: Count
    # Optional but never null: the default is not validated.
    technique: Annotated[str, Field(pattern=r"^(T[0-9]{4}(\.[0-9]{3})?|AML\.T[0-9]{4}(\.[0-9]{3})?)$")] = ""
    artifactSha256: Sha256 = ""


class Evidence(_Strict):
    schemaVersion: Version1
    scope: Literal["synthetic-lab"]
    runId: Annotated[str, Field(pattern=r"^lab-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$")]
    entityRef: Annotated[str, Field(pattern=r"^(component|resource):default/[a-z0-9][a-z0-9._-]{0,62}$")]
    catalogRevision: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    producer: Producer
    startedAt: Timestamp
    stoppedAt: Timestamp
    controls: Controls
    sensors: Annotated[list[Sensor], Field(min_length=1, max_length=6)]
    events: Annotated[list[Event], Field(max_length=200)]


class Receipt(_Strict):
    schemaVersion: Version1
    status: Literal["QUALIFIED", "UNQUALIFIED"]
    evidenceSha256: Sha256
    importedAt: Timestamp
    evidence: Evidence


def unavailable(status: str) -> dict[str, Any]:
    """An absent or refused receipt never reads as a clean or accepted lab."""
    return {
        "model": "homelab-deception-evidence-v1",
        "status": status,
        "run": None,
        "controls": None,
        "sensors": None,
        "events": None,
        "acceptance_verified": False,
        "activation_supported": False,
    }


def _instant(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _qualify(evidence: Evidence, imported: datetime, now: datetime) -> str:
    """Recompute what the importer checked: the stored status is only a claim."""
    started, stopped = _instant(evidence.startedAt), _instant(evidence.stoppedAt)
    if not started <= stopped <= imported + CLOCK_SKEW or imported > now + CLOCK_SKEW or stopped - started > MAX_RUN:
        raise ValueError("inconsistent run dates")
    sensors = {sensor.name: sensor for sensor in evidence.sensors}
    keys = {(e.sensor, e.action, e.verdict, e.technique, e.artifactSha256) for e in evidence.events}
    if len(sensors) != len(evidence.sensors) or len(keys) != len(evidence.events):
        raise ValueError("duplicate sensor or event")
    counted: Counter[str] = Counter()
    for event in evidence.events:
        if event.sensor not in sensors or not started <= _instant(event.firstSeen) <= stopped:
            raise ValueError("event outside the run")
        counted[event.sensor] += event.count
    if any(counted[name] > sensor.records for name, sensor in sensors.items()):
        raise ValueError("more events than records")
    reliable = all(sensor.dropped == 0 and sensor.records > 0 for sensor in sensors.values())
    passed = all(control == "passed" for control in evidence.controls.model_dump().values())
    return "QUALIFIED" if reliable and passed else "UNQUALIFIED"


def _latest(store: Path) -> Path | None:
    """Latest run by name; an unreadable or oversized store is an error, not an absence."""
    names: list[str] = []
    with os.scandir(store) as entries:
        for position, entry in enumerate(entries):
            if position >= MAX_ENTRIES:
                raise ValueError("too many receipts")
            if RECEIPT_NAME.fullmatch(entry.name):
                names.append(entry.name)
    return store / max(names) if names else None


def read_receipt(store: Path = STORE, now: datetime | None = None) -> Receipt | str:
    """Return the latest valid receipt, or the closed status explaining its absence.

    An invalid latest receipt is reported: falling back to an older one would hide it.
    """
    now = now or datetime.now(timezone.utc)
    try:
        path = _latest(store)
        if path is None:
            return "NOT_RUN"
        data, _digest = read_private_json(path, MAX_BYTES)
        receipt = Receipt.model_validate(data)
        canonical = json.dumps(data["evidence"], sort_keys=True, separators=(",", ":"))
        if (
            hashlib.sha256(canonical.encode()).hexdigest() != receipt.evidenceSha256
            or path.name != f"{receipt.evidence.runId}.json"
            or _qualify(receipt.evidence, _instant(receipt.importedAt), now) != receipt.status
        ):
            return "UNVERIFIED"
    except FileNotFoundError:
        return "NOT_RUN"
    except (OSError, ValueError, RecursionError):  # pydantic errors are ValueError
        return "UNVERIFIED"
    return receipt


def project(
    receipt: Receipt,
    catalog_revision: str | None,
    entity_refs: Collection[str],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Join the receipt to the current catalogue; withhold results that no longer apply."""
    now = now or datetime.now(timezone.utc)
    evidence = receipt.evidence
    if catalog_revision is None:
        status = "CATALOG_UNAVAILABLE"
    elif evidence.catalogRevision != catalog_revision:
        status = "CATALOG_DRIFT"
    elif evidence.entityRef not in entity_refs:
        status = "UNKNOWN_ENTITY"
    elif now - _instant(evidence.stoppedAt) > MAX_AGE:
        status = "STALE"
    else:
        status = receipt.status
    result = {
        **unavailable(status),
        "run": {
            "runId": evidence.runId,
            "entityRef": evidence.entityRef,
            "catalogRevision": evidence.catalogRevision,
            "producerRevision": evidence.producer.revision,
            "startedAt": evidence.startedAt,
            "stoppedAt": evidence.stoppedAt,
            "importedAt": receipt.importedAt,
        },
    }
    if status != receipt.status:
        return result
    totals: Counter[tuple[str, str, str, str]] = Counter()
    for event in evidence.events:
        totals[event.sensor, event.action, event.verdict, event.technique] += event.count
    return {
        **result,
        "controls": evidence.controls.model_dump(),
        "sensors": [sensor.model_dump() for sensor in evidence.sensors],
        "events": [
            {"sensor": sensor, "action": action, "verdict": verdict, "technique": technique or None, "count": count}
            for (sensor, action, verdict, technique), count in sorted(totals.items())
        ],
    }
