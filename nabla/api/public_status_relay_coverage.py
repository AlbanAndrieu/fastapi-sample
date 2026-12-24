# ruff: noqa: PLW0603 -- the reference count is process-local, like the relay clock.
"""Confirm a sudden drop of observed services before it replaces the last relayed batch.

TrueNAS drops UNKNOWN rows, so a service missing from a batch was not observed;
one that is really down is relayed as ``fail`` and never counts as a drop.
"""

from __future__ import annotations

# Successive healthy batches vary by one or two rows out of about 110.
_MIN_COVERAGE = 0.75
_last_active = 0
_unconfirmed = False


def hold_reason(active_rows: int) -> str | None:
    """Why this batch must not replace the last one on Cloud; the slot then retries.

    Inactive rows alone prove nothing about running services. A drop is held once:
    the retry decides, whatever it observes, so the relay is never blocked. A
    restarted process has no reference.
    """
    global _last_active, _unconfirmed
    if not active_rows:
        return "no_evidence"
    if not _unconfirmed and active_rows < _last_active * _MIN_COVERAGE:
        _unconfirmed = True
        return "partial_evidence"
    _last_active, _unconfirmed = active_rows, False
    return None
