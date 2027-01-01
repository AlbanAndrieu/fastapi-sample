"""Contracts for Betterleaks secret scanning and Gitleaks migration."""

from pathlib import Path
import re
import tomllib

import yaml


ROOT = Path(__file__).resolve().parents[2]


def test_betterleaks_is_the_only_precommit_secret_scanner() -> None:
    config = yaml.safe_load(
        (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"),
    )
    repo = next(repo for repo in config["repos"] if repo["repo"] == "https://github.com/betterleaks/betterleaks")

    assert re.fullmatch(r"v1\.\d+\.\d+", repo["rev"])
    assert len(repo["hooks"]) == 1
    assert repo["hooks"][0]["id"] == "betterleaks"
    assert repo["hooks"][0]["args"] == ["--config", ".gitleaks.toml"]
    assert all("gitleaks" not in entry["repo"].casefold() for entry in config["repos"])


def test_just_uses_betterleaks_with_existing_config() -> None:
    source = (ROOT / "justfile").read_text(encoding="utf-8")

    assert "betterleaks-v1 dir . --config .gitleaks.toml --redact" in source
    assert "betterleaks dir . --config .gitleaks.toml --redact" in source
    assert ("betterleaks-v1 git . --pre-commit --staged --config .gitleaks.toml --redact") in source
    assert ("betterleaks git . --pre-commit --staged --config .gitleaks.toml --redact") in source
    assert "command -v betterleaks-v1" in source


def test_mise_pins_stable_betterleaks_release() -> None:
    mise = tomllib.loads((ROOT / "mise.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads(
        (ROOT / "mise.lock").read_text(encoding="utf-8"),
    )

    version = mise["tools"]["betterleaks"]
    assert re.fullmatch(r"v?1\.\d+\.\d+", version)
    (entry,) = lock["tools"]["betterleaks"]
    assert entry["version"].removeprefix("v") == version.removeprefix("v")
    assert version in entry["specifiers"]
    assert entry["backend"] == "aqua:betterleaks/betterleaks"
    config = yaml.safe_load(
        (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"),
    )
    hook = next(repo for repo in config["repos"] if repo["repo"] == "https://github.com/betterleaks/betterleaks")
    assert hook["rev"].removeprefix("v") == version.removeprefix("v")
    platforms = [value for key, value in entry.items() if key.startswith("platforms.")]
    assert platforms
    for platform in platforms:
        assert re.fullmatch(r"sha256:[0-9a-f]{64}", platform["checksum"])
        assert "/releases/download/v" + version.removeprefix("v") + "/" in platform["url"]
        assert platform["provenance"] == "cosign"


def test_megalinter_uses_betterleaks_with_errors_enabled() -> None:
    config = yaml.safe_load(
        (ROOT / ".mega-linter.yml").read_text(encoding="utf-8"),
    )

    assert "REPOSITORY_BETTERLEAKS" in config["ENABLE_LINTERS"]
    assert "REPOSITORY_GITLEAKS" not in config["ENABLE_LINTERS"]
    assert config["REPOSITORY_BETTERLEAKS_CONFIG_FILE"] == ".gitleaks.toml"
    assert config["REPOSITORY_BETTERLEAKS_DISABLE_ERRORS"] is False


def test_previous_finding_exclusions_remain_available() -> None:
    config = tomllib.loads(
        (ROOT / ".gitleaks.toml").read_text(encoding="utf-8"),
    )

    assert config["extend"]["useDefault"] is True
    assert config["allowlist"]["regexes"]
    assert (ROOT / ".gitleaksignore").is_file()


def test_brew_installs_reviewed_v1_cask_instead_of_gitleaks() -> None:
    packages = (ROOT / "Brewfile").read_text(encoding="utf-8").splitlines()

    assert 'cask "betterleaks/tap/betterleaks@1"' in packages
    assert 'brew "betterleaks"' not in packages
    assert 'brew "gitleaks"' not in packages


def test_legacy_make_bridge_uses_betterleaks_just_recipe() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")

    assert "just-secrets: ## Scan local files" in makefile
    assert "\tjust secrets" in makefile
