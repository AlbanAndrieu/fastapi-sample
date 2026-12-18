"""Non-interactive GitHub origin configuration stays local and shell-safe."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

SPEC = importlib.util.spec_from_file_location(
    "configure_vcs_under_test",
    Path(__file__).resolve().parents[2] / "ccds" / "hook_utils" / "configure_vcs.py",
)
assert SPEC is not None
assert SPEC.loader is not None
vcs = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vcs)


def _git(directory: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=directory,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


def test_add_missing_origin_without_pushing(tmp_path: Path) -> None:
    directory = tmp_path / "project"
    directory.mkdir()
    _git(directory, "init", "-q")
    _git(directory, "remote", "add", "origin-extra", "https://example.test/other")
    url = "https://github.com/example/project.git"

    vcs._set_existing_github_origin(directory, url)

    assert _git(directory, "remote", "get-url", "origin") == url
    assert _git(directory, "remote", "get-url", "origin-extra") == "https://example.test/other"


def test_replace_origin_uses_exact_argv_and_preserves_other_remotes(
    tmp_path: Path,
) -> None:
    directory = tmp_path / "project"
    directory.mkdir()
    _git(directory, "init", "-q")
    _git(directory, "remote", "add", "origin", "https://example.test/old")
    _git(directory, "remote", "add", "backup", "https://example.test/backup")
    # Shell punctuation in a remote URL must remain inert data.
    url = "https://github.com/example/new.git;echo-not-executed"

    vcs._set_existing_github_origin(directory, url)

    assert _git(directory, "remote", "get-url", "origin") == url
    assert _git(directory, "remote", "get-url", "backup") == "https://example.test/backup"


def test_existing_github_repo_creates_local_origin_without_push(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory = tmp_path / "project"
    directory.mkdir()
    original_run = subprocess.run

    def fake_run(command, **kwargs):
        if command in ("gh --version", "gh auth status"):
            return subprocess.CompletedProcess(command, 0)
        return original_run(command, **kwargs)

    def fake_gh(command: str, **_kwargs):
        return SimpleNamespace(stdout="example\n" if command.startswith("api ") else "https\n")

    monkeypatch.setattr(vcs.subprocess, "run", fake_run)
    monkeypatch.setattr(vcs, "_gh", fake_gh)
    monkeypatch.setattr(vcs, "_github_repo_exists", lambda *_args: True)
    monkeypatch.setattr(
        vcs,
        "_git",
        lambda *_args, **_kwargs: pytest.fail("unexpected push"),
    )

    assert vcs.configure_github_repo(directory, "project") is True
    assert (directory / ".git").exists()
    assert _git(directory, "remote", "get-url", "origin") == ("https://github.com/example/project.git")
    assert _git(directory, "rev-list", "--all", "--count") == "0"


def test_invalid_directory_is_not_initialized(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="does not exist"):
        vcs._set_existing_github_origin(
            tmp_path / "missing",
            "https://github.com/example/demo.git",
        )


def test_protocol_fallback_produces_full_https_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(*_args, **_kwargs):
        raise subprocess.CalledProcessError(1, ["gh", "config"])

    monkeypatch.setattr(vcs, "_gh", unavailable)
    assert vcs._get_gh_remote_url("example", "demo") == ("https://github.com/example/demo.git")
