"""Bounded, fail-closed read of private read-only JSON evidence files.

Common filesystem policy for SAST, CTEM crypto and approved pin receipts.
This module does NOT validate the producer, attest a scan or authorize actions.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import time
from pathlib import Path
from typing import Any


class StaleEvidenceError(ValueError):
    """The local mtime gate rejected an old report (not a provenance proof)."""


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate key")
        value[key] = item
    return value


def _reject_constant(_value: str) -> None:
    raise ValueError("nonfinite JSON value")


def read_private_json(
    path: Path, limit: int, *, max_age_seconds: int | None = None
) -> tuple[Any, str]:
    """Read one bounded, root/process-owned private file without following links.

    The caller owns schema validation and any generated_at/freshness policies.
    A stable inode, SHA-256 digest and mtime do not prove source authenticity.
    """
    if (
        not path.is_absolute()
        or path.parent.is_symlink()
        or path.parent.resolve() != path.parent
    ):
        raise ValueError("noncanonical evidence path")
    if path.parent.stat().st_mode & 0o022:
        raise ValueError("unsafe evidence parent")
    if limit <= 0 or (max_age_seconds is not None and max_age_seconds <= 0):
        raise ValueError("invalid private evidence bounds")
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb"
    ) as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_mode & 0o077
            or info.st_uid not in {0, os.geteuid()}
            or info.st_nlink != 1
            or not 0 < info.st_size <= limit
        ):
            raise ValueError("unsafe evidence file")
        if max_age_seconds is not None:
            age_seconds = time.time() - info.st_mtime
            if age_seconds < -300:
                raise ValueError("future evidence")
            if age_seconds > max_age_seconds:
                raise StaleEvidenceError
        raw = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        identity = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_uid",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        if len(raw) != info.st_size or any(
            getattr(info, key) != getattr(after, key) for key in identity
        ):
            raise ValueError("evidence changed during read")
        try:
            visible = path.lstat()
        except FileNotFoundError as exc:
            raise ValueError("evidence disappeared during read") from exc
        if (
            not stat.S_ISREG(visible.st_mode)
            or (visible.st_dev, visible.st_ino) != (info.st_dev, info.st_ino)
        ):
            raise ValueError("evidence replaced during read")
    data = json.loads(
        raw,
        object_pairs_hook=_unique_pairs,
        parse_constant=_reject_constant,
    )
    return data, hashlib.sha256(raw).hexdigest()
