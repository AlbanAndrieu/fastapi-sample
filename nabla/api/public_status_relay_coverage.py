"""Confirm a sudden drop of observed services before it replaces the last relayed batch.

TrueNAS drops UNKNOWN rows, so a service missing from a batch was not observed;
one that is really down is relayed as ``fail`` and never counts as a drop.
"""

from __future__ import annotations

from dataclasses import dataclass

# Successive healthy batches vary by one or two rows out of about 110.
_MIN_COVERAGE = 0.75


@dataclass
class _Reference:
    """Last batch accepted by this process, and whether a drop awaits its retry."""

    active_rows: int = 0
    drop_held: bool = False


_reference = _Reference()


def hold_reason(active_rows: int) -> str | None:
    """Why this batch must not replace the last one on Cloud; the slot then retries.

    Inactive rows alone prove nothing about running services. A drop is held once:
    the retry decides, whatever it observes, so the relay is never blocked. A
    restarted process has no reference.
    """
    if not active_rows:
        return "no_evidence"
    if not _reference.drop_held and active_rows < _reference.active_rows * _MIN_COVERAGE:
        _reference.drop_held = True
        return "partial_evidence"
    _reference.active_rows, _reference.drop_held = active_rows, False
    return None
