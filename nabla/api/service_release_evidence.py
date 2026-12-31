"""REL-01 v1: deterministic, private per-component Release evidence.

Collectors verify and normalize the facts before constructing this model. This
module is deliberately network-free and does not change the existing version
report, health aggregation or OWNER/public access policy.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

SCHEMA_VERSION = 1
SEMVER = re.compile(r"v?(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})(?:\+[A-Za-z0-9.-]{1,60})?")
CALVER = re.compile(r"v?([0-9]{4})\.([0-9]{1,2})(?:\.([0-9]{1,8}))?")
VENDOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,79}")
CVE = re.compile(r"CVE-[0-9]{4}-[0-9]{4,19}")
REVISION = re.compile(r"sha256:[a-f0-9]{64}")
FLOATING = {"latest", "main", "master", "stable", "main-stable", "edge", "nightly", "unknown"}
BOTS = frozenset({"renovate", "dependabot"})
AGES = {
    "runtime": timedelta(minutes=15),
    "upstream": timedelta(days=1),
    "lifecycle": timedelta(days=1),
    "freshrss": timedelta(days=1),
    "opencve": timedelta(hours=1),
    "renovate": timedelta(days=1),
    "dependabot": timedelta(days=1),
}


class ReleaseState(StrEnum):
    NOT_APPLICABLE = "not_applicable"
    OK = "ok"
    WARN = "warn"
    CRITICAL = "critical"
    FAIL = "fail"


PRIORITY = {state: index for index, state in enumerate(ReleaseState)}


@dataclass(frozen=True)
class Evidence:
    axis: str
    component: str
    entity_ref: str
    product: str
    catalog_revision: str
    observed_at: datetime
    source: str
    status: str
    reason: str = ""


@dataclass(frozen=True)
class VersionPolicy:
    strategy: str
    lifecycle: str
    target: str
    support: str
    # CalVer and vendor schemes do not imply breaking migrations from numbers.
    major_required: bool | None = None
    target_relation: str | None = None  # vendor: newer, same or older


@dataclass(frozen=True)
class Advisory:
    cve: str
    product: str
    observed_version: str
    severity: str
    applicable: bool | None
    fixed_version: str | None = None
    fix_verified: bool = False
    cvss: float | None = None
    source: str = ""


@dataclass(frozen=True)
class ComponentRelease:
    entity_ref: str
    component: str
    catalog_revision: str
    product: str
    observed_version: str
    declared_version: str
    policy: VersionPolicy
    evidence: tuple[Evidence, ...]
    advisories: tuple[Advisory, ...] = ()
    expected_bots: tuple[str, ...] = ("renovate", "dependabot")
    exclusion_reason: str = ""
    exclusion_verified: bool = False


@dataclass(frozen=True)
class ReleaseVerdict:
    state: ReleaseState
    reasons: tuple[str, ...]
    critical_advisories: tuple[Advisory, ...] = ()
    schema_version: int = SCHEMA_VERSION
    components: tuple[tuple[ComponentRelease, ReleaseVerdict], ...] = ()


def _parsed_version(value: str, strategy: str) -> tuple[int, int, int] | None:
    pattern = SEMVER if strategy == "semver" else CALVER if strategy == "calver" else None
    match = pattern.fullmatch(value) if pattern else None
    if not match:
        return None
    first, second, third = (int(part or 0) for part in match.groups())
    if strategy == "calver" and not 1 <= second <= 12:
        return None
    return first, second, third


def _vendor_version(value: str) -> bool:
    return bool(VENDOR.fullmatch(value) and value.lower() not in FLOATING)


def _vendor_relation(observed: str, policy: VersionPolicy) -> tuple[str, bool] | None:
    if not (_vendor_version(observed) and _vendor_version(policy.target)):
        return None
    if policy.target_relation not in {"newer", "same", "older"} or policy.major_required is None:
        return None
    if (observed == policy.target) != (policy.target_relation == "same"):
        return None
    return policy.target_relation, policy.major_required


def _numeric_relation(observed: str, policy: VersionPolicy) -> tuple[str, bool] | None:
    actual = _parsed_version(observed, policy.strategy)
    target = _parsed_version(policy.target, policy.strategy)
    if actual is None or target is None:
        return None
    relation = "newer" if target > actual else "older" if target < actual else "same"
    if policy.strategy == "semver":
        major = target[0] > actual[0]
        if policy.major_required is not None and major != policy.major_required:
            return None
    else:
        if policy.major_required is None:
            return None
        major = policy.major_required
    return relation, major


def _version_relation(observed: str, policy: VersionPolicy) -> tuple[str, bool] | None:
    comparison = _vendor_relation(observed, policy) if policy.strategy == "vendor" else _numeric_relation(observed, policy)
    if comparison is None:
        return None
    relation, major = comparison
    return None if major and relation != "newer" else comparison


def _policy_reasons(row: ComponentRelease) -> tuple[set[str], bool, set[str]]:
    policy = row.policy
    if policy.lifecycle not in {"maintained_lts", "explicit_no_lts"}:
        return {"lifecycle_unknown"}, False, set()
    if policy.support not in {"maintained", "eol"}:
        return {"runtime_support_unknown"}, False, set()
    relation = _version_relation(row.observed_version, policy)
    if relation is None:
        return {"version_or_policy_unverified"}, False, set()
    direction, major = relation
    if policy.support == "eol" and not major:
        return {"eol_without_verified_major_target"}, False, set()
    notes = {"explicit_no_lts"} if policy.lifecycle == "explicit_no_lts" else set()
    if direction == "newer" and not major:
        notes.add("minor_or_patch_available")
    elif direction == "older":
        notes.add("target_older_no_downgrade")
    return set(), major, notes


def _check_reason(check: Evidence, row: ComponentRelease, now: datetime) -> str | None:
    if (check.entity_ref, check.component, check.product, check.catalog_revision) != (
        row.entity_ref,
        row.component,
        row.product,
        row.catalog_revision,
    ):
        return "identity_mismatch"
    if not check.source.strip() or check.observed_at.tzinfo is None or now.tzinfo is None:
        return "unverified"
    age = now - check.observed_at
    if not timedelta(0) <= age <= AGES[check.axis]:
        return "stale"
    if check.axis in BOTS and check.axis not in row.expected_bots:
        return None if check.status == "not_applicable" and check.reason.strip() else "scope_unverified"
    return None if check.status == "ok" else "failed"


def _evidence_reasons(row: ComponentRelease, now: datetime) -> set[str]:
    reasons: set[str] = set()
    seen: set[str] = set()
    if not set(row.expected_bots) <= BOTS or len(set(row.expected_bots)) != len(row.expected_bots):
        reasons.add("bot_scope_ambiguous")
    for check in row.evidence:
        if check.axis not in AGES or check.axis in seen:
            reasons.add("evidence_axis_ambiguous")
            continue
        seen.add(check.axis)
        reason = _check_reason(check, row, now)
        if reason:
            reasons.add(f"{check.axis}_{reason}")
    return reasons | {f"{axis}_missing" for axis in AGES.keys() - seen}


def _is_critical(advisory: Advisory) -> bool:
    return advisory.severity.upper() == "CRITICAL" or (advisory.cvss is not None and 9 <= advisory.cvss <= 10)


def _fix_valid(row: ComponentRelease, notice: Advisory) -> bool:
    fixed = notice.fixed_version
    if not notice.fix_verified or not fixed or fixed == row.observed_version:
        return False
    if row.policy.strategy == "vendor":
        return _vendor_version(fixed)
    actual = _parsed_version(row.observed_version, row.policy.strategy)
    target = _parsed_version(fixed, row.policy.strategy)
    return actual is not None and target is not None and target > actual


def _advisory_reasons(row: ComponentRelease) -> tuple[set[str], tuple[Advisory, ...]]:
    errors: set[str] = set()
    critical = []
    for notice in row.advisories:
        if notice.product != row.product or notice.observed_version != row.observed_version:
            continue
        if not CVE.fullmatch(notice.cve) or not notice.source.strip() or notice.applicable is None:
            errors.add("opencve_advisory_unverified")
            continue
        if not notice.applicable:
            continue
        if notice.severity.upper() not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"} and notice.cvss is None:
            errors.add("opencve_severity_unverified")
            continue
        if notice.cvss is not None and not 0 <= notice.cvss <= 10:
            errors.add("opencve_severity_unverified")
            continue
        if not _is_critical(notice):
            continue
        critical.append(notice)
        if not _fix_valid(row, notice):
            errors.add("critical_fix_unverified")
    return errors, tuple(sorted(critical, key=lambda advisory: advisory.cve))


def _identity_valid(row: ComponentRelease) -> bool:
    return bool(row.entity_ref and row.component and row.product and REVISION.fullmatch(row.catalog_revision))


def evaluate_component(row: ComponentRelease, *, now: datetime) -> ReleaseVerdict:
    """Fail closed: errors > applicable critical patch > major migration > OK."""
    if row.exclusion_reason.strip() and row.exclusion_verified and _identity_valid(row):
        return ReleaseVerdict(ReleaseState.NOT_APPLICABLE, ("explicit_exclusion",))
    errors = _evidence_reasons(row, now)
    if row.exclusion_reason.strip() or row.exclusion_verified:
        errors.add("exclusion_unverified")
    if not _identity_valid(row):
        errors.add("identity_unverified")
    if not row.declared_version.strip():
        errors.add("declared_version_missing")
    policy_errors, major, notes = _policy_reasons(row)
    advisory_errors, critical = _advisory_reasons(row)
    errors |= policy_errors | advisory_errors
    reasons = errors | notes
    if critical:
        reasons.add("critical_patch_required" if not advisory_errors else "critical_advisory")
    if major:
        reasons.add("major_upgrade_required")
    if errors:
        state = ReleaseState.FAIL
    elif critical:
        state = ReleaseState.CRITICAL
    elif major:
        state = ReleaseState.WARN
    else:
        state = ReleaseState.OK
        reasons.add("no_major_upgrade_required")
    return ReleaseVerdict(state, tuple(sorted(reasons)), critical)


def evaluate_service(rows: tuple[ComponentRelease, ...], *, now: datetime) -> ReleaseVerdict:
    if not rows:
        return ReleaseVerdict(ReleaseState.FAIL, ("components_missing",))
    results = [evaluate_component(row, now=now) for row in rows]
    reasons = {reason for result in results for reason in result.reasons}
    critical = tuple(notice for result in results for notice in result.critical_advisories)
    identities = {(row.entity_ref, row.catalog_revision) for row in rows}
    components = {row.component for row in rows}
    if len(identities) != 1 or len(components) != len(rows):
        reasons.add("component_identity_ambiguous")
        state = ReleaseState.FAIL
    else:
        state = max((result.state for result in results), key=PRIORITY.__getitem__)
    return ReleaseVerdict(state, tuple(sorted(reasons)), critical, components=tuple(zip(rows, results, strict=True)))
