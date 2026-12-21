"""Les overrides ajv d'eslint restent en ajv 6 et le lock npm reste installable par ``npm ci``."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str) -> dict:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def test_eslint_nested_ajv_overrides_stay_on_ajv_6() -> None:
    """eslint 9 et @eslint/eslintrc appellent l'API ajv 6 : ajv 8 casse eslint et désynchronise le lock."""
    overrides = _load("package.json")["overrides"]
    for parent in ("eslint", "@eslint/eslintrc"):
        assert overrides[parent]["ajv"].startswith("^6."), parent


def test_lockfile_keeps_the_root_ajv_8_required_by_the_override() -> None:
    """``npm ci`` échoue (« Missing: ajv@8… from lock file ») si l'entrée racine disparaît."""
    root_range = _load("package.json")["overrides"]["ajv"]
    major = re.match(r"\^(\d+)\.", root_range).group(1)
    entry = _load("package-lock.json")["packages"].get("node_modules/ajv")
    assert entry is not None, "node_modules/ajv absent du lock"
    assert entry["version"].split(".")[0] == major


def test_renovate_never_bumps_the_ajv_6_overrides() -> None:
    rules = _load("renovate.json")["packageRules"]
    assert any(rule.get("matchDepNames") == ["ajv"] and rule.get("enabled") is False and "6" in rule.get("matchCurrentValue", "") for rule in rules)
