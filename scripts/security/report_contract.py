"""Pure scanner report validation, independent of the legacy LAN importer."""

from __future__ import annotations

import json

MAX_REPORT_BYTES = 20 * 1024 * 1024


def validate_prowler(content: bytes) -> int:
    """Accept only nonempty native GitHub OCSF evidence from the scoped scanner."""
    report = json.loads(content)
    if not isinstance(report, list) or not report:
        raise ValueError("missing Prowler OCSF findings")
    failed = 0
    for finding in report:
        if not isinstance(finding, dict):
            raise ValueError("invalid Prowler OCSF finding")
        cloud = finding.get("cloud")
        status = finding.get("status_code")
        if (
            not isinstance(cloud, dict)
            or cloud.get("provider") != "github"
            or status not in ("PASS", "FAIL", "MANUAL", "MUTED")
            or not isinstance(finding.get("finding_info"), dict)
            or not isinstance(finding.get("message"), str)
        ):
            raise ValueError("invalid or non-GitHub Prowler evidence")
        failed += status == "FAIL"
    return failed
