"""Offline contracts for the compact pytest runner (no uv or network required)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "scripts" / "run-pytest-compact.sh"


@pytest.mark.parametrize(
    ("exit_code", "output", "expected"),
    [
        (0, "1 passed in 0.01s\n", "1 passed"),
        (1, "FAILED tests/test_x.py::test_x - AssertionError\n", "FAILED tests/test_x.py"),
        (2, "ImportError: missing optional module\n", "ImportError: missing optional module"),
    ],
)
def test_runner_preserves_exit_code_and_compact_diagnostics(
    tmp_path: Path,
    exit_code: int,
    output: str,
    expected: str,
) -> None:
    """Fake uv provides deterministic pytest output without downloading dependencies."""
    uv = tmp_path / "uv"
    uv.write_text(
        '#!/bin/sh\nprintf \'%s\\n\' "$FAKE_PYTEST_OUTPUT"\nexit "$FAKE_PYTEST_EXIT"\n',
        encoding="utf-8",
    )
    uv.chmod(0o755)
    log = tmp_path / "pytest.log"
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}",
        "PYTEST_LOG_FILE": str(log),
        "FAKE_PYTEST_OUTPUT": output.rstrip("\n"),
        "FAKE_PYTEST_EXIT": str(exit_code),
    }
    result = subprocess.run(
        ["bash", str(RUNNER)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == exit_code
    assert expected in result.stdout + result.stderr
    assert log.exists() is (exit_code != 0)


def test_runner_rejects_non_numeric_limit_without_running_uv(tmp_path: Path) -> None:
    env = {**os.environ, "PYTEST_FAILURE_SUMMARY_LINES": "bad"}
    result = subprocess.run(
        ["bash", str(RUNNER)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 2
    assert "non-negative integer" in result.stderr


def test_runner_caps_failure_summary(tmp_path: Path) -> None:
    """Keep at most 40 lines of failure detail even if 100 are requested."""
    uv = tmp_path / "uv"
    uv.write_text(
        '#!/bin/sh\ni=1\nwhile [ "$i" -le 100 ]; do\n  echo "FAILED tests/test_$i.py::case - assertion"\n  i=$((i + 1))\ndone\nexit 1\n',
        encoding="utf-8",
    )
    uv.chmod(0o755)
    log = tmp_path / "full.log"
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}",
        "PYTEST_LOG_FILE": str(log),
        "PYTEST_FAILURE_SUMMARY_LINES": "100",
    }
    result = subprocess.run(
        ["bash", str(RUNNER)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 1
    lines = [line for line in result.stderr.splitlines() if line.startswith("FAILED ")]
    assert len(lines) == 40
    assert log.exists()


@pytest.mark.parametrize(
    ("limit", "expected_count"),
    [
        ("0009", 9),
        ("0", 0),
        ("0000000000000009", 9),
        ("0000000000000000", 0),
        ("999999999999999999999999999", 40),
    ],
)
def test_numeric_limits_are_decimal_and_bounded(
    tmp_path: Path,
    limit: str,
    expected_count: int,
) -> None:
    """Leading zeroes and huge limits must not break Bash arithmetic."""
    uv = tmp_path / "uv"
    uv.write_text(
        '#!/bin/sh\ni=1\nwhile [ "$i" -le 100 ]; do\n  echo "FAILED test_$i - fail"\n  i=$((i + 1))\ndone\nexit 1\n',
        encoding="utf-8",
    )
    uv.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}",
        "PYTEST_LOG_FILE": str(tmp_path / "full.log"),
        "PYTEST_FAILURE_SUMMARY_LINES": limit,
    }
    result = subprocess.run(
        ["bash", str(RUNNER)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 1
    assert (
        len(
            [line for line in result.stderr.splitlines() if line.startswith("FAILED ")],
        )
        == expected_count
    )
    assert (tmp_path / "full.log").exists()


def test_default_log_name_is_unique_per_process() -> None:
    """Deux runs de la même seconde ne partagent pas un journal que l'un supprimerait."""
    runner = RUNNER.read_text(encoding="utf-8")
    assert "-$$.log}" in runner
    assert "-$.log}" not in runner


def test_quality_gate_keeps_bounded_failure_diagnostics() -> None:
    """Reducing agent output must not disable the canonical security gate."""
    gate = (ROOT / "scripts" / "agent-quality-gate.sh").read_text(encoding="utf-8")
    assert 'LOG_TAIL="${QUALITY_LOG_TAIL:-20}"' in gate
    assert "LOG_TAIL=80" in gate
    assert "bash scripts/quality-gate.sh --publish" in gate
    assert "bash scripts/quality-gate.sh" in gate


def test_runner_forwards_pytest_arguments_unchanged(tmp_path: Path) -> None:
    """The compact wrapper must not alter targeted pytest selection."""
    uv = tmp_path / "uv"
    uv.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$@" > "$FAKE_ARGS_LOG"\necho "1 passed in 0.01s"\n',
        encoding="utf-8",
    )
    uv.chmod(0o755)
    args_log = tmp_path / "args.log"
    env = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}",
        "FAKE_ARGS_LOG": str(args_log),
        "PYTEST_LOG_FILE": str(tmp_path / "pytest.log"),
    }
    result = subprocess.run(
        ["bash", str(RUNNER), "tests/unit/test_example.py", "-k", "test_specific"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0
    assert args_log.read_text(encoding="utf-8").splitlines() == [
        "run",
        "--no-sync",
        "pytest",
        "-q",
        "-p",
        "no:sugar",
        "--disable-warnings",
        "--tb=short",
        "tests/unit/test_example.py",
        "-k",
        "test_specific",
    ]
