"""Offline lifecycle evidence: distinguish EOL, maintained and unknown."""

from datetime import datetime, timedelta, timezone

from nabla.api.service_lifecycle import lifecycle_evidence, lts_policy_state, support_state


def test_lifecycle_distinguishes_supported_non_lts_and_eol() -> None:
    now = datetime(2026, 12, 14, tzinfo=timezone.utc)
    payload = {
        "generated_at": now.isoformat(),
        "result": {
            "releases": [
                {"name": "3.13", "isLts": True, "isMaintained": True, "isEol": False, "latest": {"name": "3.13.7"}},
                {"name": "3.16", "isLts": False, "isMaintained": True, "isEol": False, "latest": {"name": "3.16.0"}},
                {"name": "3.15", "isLts": False, "isMaintained": False, "isEol": True, "latest": {"name": "3.15.1"}},
            ],
        },
    }
    evidence = lifecycle_evidence(payload, now=now)
    assert lts_policy_state(evidence) == "maintained_lts"
    assert support_state("3.16.0", evidence, today=now.date()) == "maintained"
    assert support_state("v3.15.1", evidence, today=now.date()) == "eol"
    assert support_state("3.13.2", evidence, today=now.date()) == "maintained"
    for tag in ("3.13", "3.13.8", "3.13.2-alpine", "latest", "", "1." + "9" * 100 + ".0"):
        assert support_state(tag, evidence, today=now.date()) == "unknown"
    assert support_state("3.13.2", evidence, today=now.date(), stale=True) == "stale"
    payload["generated_at"] = (now - timedelta(days=3)).isoformat()
    assert lifecycle_evidence(payload, now=now) == {}


def test_lts_policy_does_not_conflate_missing_and_expired() -> None:
    assert lts_policy_state(None) == "unknown"
    assert lts_policy_state({"cycles": [{"isLts": False}]}) == "no_lts_listed"
    assert lts_policy_state({"cycles": [{"isLts": True, "isEol": True}]}) == "no_maintained_lts"
    assert lts_policy_state({"cycles": [{"isLts": True}]}) == "unknown"


def test_ambiguous_cycles_and_inconsistent_dates_are_unknown() -> None:
    now = datetime(2026, 12, 14, tzinfo=timezone.utc)
    cycle = {"name": "3.13", "isEol": False, "isMaintained": True, "latest": {"name": "3.13.7"}}
    evidence = {"cycles": [cycle, {**cycle, "name": "3"}]}
    assert support_state("3.13.2", evidence, today=now.date()) == "unknown"
    evidence = {"cycles": [{**cycle, "eolFrom": "2026-12-01"}]}
    assert support_state("3.13.2", evidence, today=now.date()) == "unknown"
