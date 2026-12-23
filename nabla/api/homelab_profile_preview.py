"""Private Compose operational-profile preview DTO and validation boundary.

This module does not read files, fetch a URL, authorize an operation, or infer
runtime state. A future OWNER collector must authenticate and age its input,
provide expected revisions independently, and gate all access before calling it.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

MAX_APPS = 4096
AppId = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$", max_length=128)]
Revision = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$", min_length=71, max_length=71)]
EntityRef = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]*:[a-z0-9_.-]+/[a-z0-9_.-]+$", max_length=192)]
Profile = Literal["core", "devsecops", "private-ai", "smart-home-security", "media", "maintenance", "eco-night"]
AppList = Annotated[list[AppId], Field(max_length=MAX_APPS)]
Wave = Annotated[list[AppId], Field(min_length=1, max_length=MAX_APPS)]
Waves = Annotated[list[Wave], Field(max_length=MAX_APPS)]


class StrictPreviewModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class ProfileDelta(StrictPreviewModel):
    schemaVersion: Literal[1]
    mode: Literal["REVIEW_ONLY"]
    snapshotRevision: Revision
    snapshotState: Literal["UNVERIFIED"]
    currentProfileVerified: Literal[False]
    keptRunning: AppList
    stoppedTargetReview: AppList
    targetStateReview: AppList
    runningOutsideTargetReview: AppList
    outsideStateReview: AppList
    outsideStopped: AppList
    unmappedObservedApps: AppList
    nonActiveCatalogRunning: AppList
    applySupported: Literal[False]


class OperationalProfilePreview(StrictPreviewModel):
    schemaVersion: Literal[1]
    mode: Literal["read-only-preview"]
    profiles: Annotated[list[Profile], Field(min_length=1, max_length=7)]
    catalogRevision: Revision
    operatorRevision: Revision
    profileRevision: Revision
    rootEntityRefs: Annotated[list[EntityRef], Field(min_length=1, max_length=MAX_APPS)]
    rootApps: Annotated[list[AppId], Field(min_length=1, max_length=MAX_APPS)]
    dependencyApps: AppList
    externalDependenciesNotVerified: AppList
    observedOutsideProfile: AppList
    delta: ProfileDelta
    securityAccepted: Literal[False]
    resourceBudgetAccepted: Literal[False]
    applySupported: Literal[False]


ReceiptKind = Literal["isolation", "resource", "rollback"]
RECEIPT_KINDS: tuple[ReceiptKind, ...] = ("isolation", "resource", "rollback")
RECEIPT_MAX_AGE = timedelta(hours=24)
_RECEIPT_CLOCK_SKEW = timedelta(minutes=5)


class ProfileReceipt(StrictPreviewModel):
    """Reçu Compose v1 expurgé : aucun détail runtime, seulement identité et résultat."""

    schemaVersion: Literal[1]
    kind: ReceiptKind
    profileRevision: Revision
    sourceSha: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    checkedAt: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")]
    result: Literal["PASS", "FAIL", "NOT_RUN"]


class ReceiptStatus(StrictPreviewModel):
    """Projection d'un reçu ; RECEIVED n'est jamais une acceptation."""

    kind: ReceiptKind
    state: Literal["NOT_RUN", "REFUSED", "FAILED", "STALE", "RECEIVED"]
    checkedAt: str | None = None
    sourceSha: str | None = None


def _receipt_status(kind: ReceiptKind, candidates: list[object], expected_profile_revision: str, now: datetime) -> ReceiptStatus:
    if not candidates:
        return ReceiptStatus(kind=kind, state="NOT_RUN")
    if len(candidates) > 1:
        return ReceiptStatus(kind=kind, state="REFUSED")
    try:
        receipt = ProfileReceipt.model_validate(candidates[0])
        checked = datetime.strptime(receipt.checkedAt, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except (ValidationError, ValueError):
        return ReceiptStatus(kind=kind, state="REFUSED")
    if receipt.profileRevision != expected_profile_revision:
        return ReceiptStatus(kind=kind, state="REFUSED")
    state: Literal["NOT_RUN", "FAILED", "STALE", "RECEIVED"]
    if receipt.result == "NOT_RUN":
        state = "NOT_RUN"
    elif receipt.result == "FAIL":
        state = "FAILED"
    elif checked > now + _RECEIPT_CLOCK_SKEW or now - checked > RECEIPT_MAX_AGE:
        state = "STALE"
    else:
        state = "RECEIVED"
    return ReceiptStatus(kind=kind, state=state, checkedAt=receipt.checkedAt, sourceSha=receipt.sourceSha)


def project_profile_receipts(raw: object, *, expected_profile_revision: str, now: datetime) -> tuple[ReceiptStatus, ...]:
    """Un statut par type de reçu ; absent, invalide, autre révision ou périmé ne donne jamais RECEIVED."""
    entries = raw if isinstance(raw, list) else []
    by_kind: dict[str, list[object]] = {kind: [] for kind in RECEIPT_KINDS}
    for entry in entries[: len(RECEIPT_KINDS) * 4]:
        kind = entry.get("kind") if isinstance(entry, dict) else None
        if kind in by_kind:
            by_kind[kind].append(entry)
    return tuple(_receipt_status(kind, by_kind[kind], expected_profile_revision, now) for kind in RECEIPT_KINDS)


class OperationalProfileReview(StrictPreviewModel):
    """Display-only projection; no current profile, budget or provenance inferred."""

    schemaVersion: Literal[1] = 1
    observation: Literal["UNVERIFIED_OFFLINE_SNAPSHOT"] = "UNVERIFIED_OFFLINE_SNAPSHOT"
    currentProfile: None = None
    observedAt: None = None
    resourceBudgetAccepted: Literal[False] = False
    applySupported: Literal[False] = False
    preview: OperationalProfilePreview
    startWaves: Waves
    stopWaves: Waves
    receipts: tuple[ReceiptStatus, ...] = tuple(ReceiptStatus(kind=kind, state="NOT_RUN") for kind in RECEIPT_KINDS)


def _unique(values: Sequence[str]) -> set[str]:
    result = set(values)
    if len(result) != len(values):
        raise ValueError("duplicate profile preview identity")
    return result


def _disjoint(*groups: list[str]) -> set[str]:
    result: set[str] = set()
    for group in groups:
        members = _unique(group)
        if members & result:
            raise ValueError("overlapping profile preview groups")
        result.update(members)
    return result


def _check_waves(result: OperationalProfileReview, candidate: set[str]) -> None:
    """No wave is a command; it must cover the exact candidate once and reverse canonically."""
    # Validate total size before constructing the flattened set.
    if sum(map(len, result.startWaves)) != len(candidate) or sum(map(len, result.stopWaves)) != len(candidate):
        raise ValueError("invalid profile wave size")
    if _disjoint(*result.startWaves) != candidate or result.stopWaves != [list(reversed(wave)) for wave in reversed(result.startWaves)]:
        raise ValueError("inconsistent profile waves")


def project_operational_profile_review(
    raw: object,
    *,
    expected_catalog_revision: str,
    expected_operator_revision: str,
    expected_profile_revision: str,
    now: datetime | None = None,
) -> OperationalProfileReview:
    """Validate the v1 Compose planner output without trusting its assertions.

    Expected revisions come from the trusted local contract, not the incoming
    preview itself. Matching them does not prove a snapshot's provenance or age.
    Caller must not log raw input / Pydantic errors. Unknown versions fail closed.
    """
    if not isinstance(raw, dict) or not isinstance(raw.get("profile_preview"), dict):
        raise ValueError("missing profile preview")
    source = raw["profile_preview"]
    delta = source.get("delta")
    if (
        type(source.get("schemaVersion")) is not int
        or not isinstance(delta, dict)
        or type(delta.get("schemaVersion")) is not int
        or any(source.get(field) is not False for field in ("securityAccepted", "resourceBudgetAccepted", "applySupported"))
        or any(delta.get(field) is not False for field in ("currentProfileVerified", "applySupported"))
    ):
        raise ValueError("profile preview is not review-only")
    # The redundant free-form `profile` string is deliberately not exported.
    # All other metadata fields are versioned and validated, including unknowns.
    try:
        preview = OperationalProfilePreview.model_validate({key: value for key, value in source.items() if key != "profile"})
        result = OperationalProfileReview.model_validate(
            {
                "preview": preview,
                "startWaves": raw.get("start_waves"),
                "stopWaves": raw.get("stop_waves"),
            },
        )
    except ValidationError:
        raise ValueError("invalid private profile preview") from None
    expected = (expected_catalog_revision, expected_operator_revision, expected_profile_revision)
    if (preview.catalogRevision, preview.operatorRevision, preview.profileRevision) != expected:
        raise ValueError("profile preview revision mismatch")
    _unique(preview.profiles)
    _unique(preview.rootEntityRefs)
    _unique(preview.externalDependenciesNotVerified)
    candidate = _disjoint(preview.rootApps, preview.dependencyApps)
    target = _disjoint(preview.delta.keptRunning, preview.delta.stoppedTargetReview, preview.delta.targetStateReview)
    outside = _disjoint(preview.delta.runningOutsideTargetReview, preview.delta.outsideStateReview, preview.delta.outsideStopped)
    if target != candidate or candidate & outside:
        raise ValueError("inconsistent profile delta membership")
    if not _unique(preview.observedOutsideProfile) <= outside:
        raise ValueError("inconsistent outside profile observation")
    if not _unique(preview.delta.unmappedObservedApps) <= outside:
        raise ValueError("inconsistent unmapped observation")
    if not _unique(preview.delta.nonActiveCatalogRunning) <= set(preview.delta.runningOutsideTargetReview):
        raise ValueError("inconsistent non-active observation")
    _check_waves(result, candidate)
    # Reçus Compose facultatifs : leur absence reste NOT_RUN, sans invalider le preview.
    receipts = project_profile_receipts(raw.get("receipts"), expected_profile_revision=expected_profile_revision, now=now or datetime.now(UTC))
    return result.model_copy(update={"receipts": receipts})
