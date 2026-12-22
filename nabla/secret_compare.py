"""Constant-time comparison for caller-supplied credentials."""

from __future__ import annotations

from secrets import compare_digest


def secrets_match(provided: str, expected: str) -> bool:
    """Compare as bytes: ``compare_digest`` raises TypeError on non-ASCII ``str``.

    Header and query values may hold any character, so comparing them as text
    lets an anonymous caller turn a refusal into a 500.
    """
    return compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))
