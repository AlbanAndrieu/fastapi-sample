"""Private Compose operational-profile preview DTO and validation boundary.

This module does not read files, fetch a URL, authorize an operation, or infer
runtime state. A future OWNER collector must authenticate and age its input,
provide expected revisions independently, and gate all access before calling it.
"""

from __future__ import annotations

from collections.abc import Sequence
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
    return result
