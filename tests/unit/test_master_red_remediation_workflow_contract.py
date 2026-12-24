"""Contracts for post-merge master-red detection and remediation scaffolding."""

import os
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
MASTER_RED = ROOT / ".github/workflows/master-red-remediation.yml"
PYTHON = ROOT / ".github/workflows/python.yml"
PRODUCTION_SMOKE = ROOT / ".github/workflows/master-smoke.yml"
CODEQL = ROOT / ".github/workflows/codeql.yml"
ZAP = ROOT / ".github/workflows/security-zap.yml"


def test_post_merge_gate_covers_quality_runtime_and_security_surfaces() -> None:
    workflow = MASTER_RED.read_text(encoding="utf-8")

    assert "branches: [master]" in workflow
    assert "workflow_dispatch:" in workflow
    assert "uses: $/.github/workflows/python.yml" in workflow
    assert "uses: $/.github/workflows/master-smoke.yml" in workflow
    assert "uses: $/.github/workflows/codeql.yml" in workflow
    assert "uses: $/.github/workflows/security-zap.yml" in workflow
    assert "run_codeql" in workflow
    assert "run_zap" in workflow
    assert "git diff --name-only" in workflow

    for reusable in (PYTHON, PRODUCTION_SMOKE, CODEQL, ZAP):
        assert "workflow_call:" in reusable.read_text(encoding="utf-8")


def test_master_red_reuses_one_issue_and_never_creates_draft_noise() -> None:
    workflow = MASTER_RED.read_text(encoding="utf-8")
    assert "name: Track latest master in one manual-safe status comment" in workflow
    assert "scripts/ci/master_red_issue.py --apply" in workflow
    assert "issues: write" in workflow
    assert "GH_TOKEN: ${{ github.token }}" in workflow
    assert "if: ${{ always() && !cancelled() }}" in workflow
    assert "GITHUB_RUN_NUMBER" not in workflow  # supplied by Actions runtime
    for forbidden in (
        "gh issue create",
        "gh pr create",
        "gh issue edit",
        "MASTER_REMEDIATION_TOKEN",
        "remediation/master-red-",
    ):
        assert forbidden not in workflow


def test_superseded_master_sha_cannot_create_false_remediation_noise() -> None:
    workflow = MASTER_RED.read_text(encoding="utf-8")

    assert "group: master-red-remediation-${{ github.ref }}" in workflow
    assert "cancel-in-progress: true" in workflow
    assert workflow.count("always() && !cancelled()") >= 2
    assert "Keep red master visible until remediation" in workflow


def _git(repo: Path, *args: str) -> str:
    identity = ["-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
    return subprocess.run(["git", *identity, *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def _commit(repo: Path, path: str) -> str:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(path, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", path)
    return _git(repo, "rev-parse", "HEAD")


@pytest.mark.parametrize(
    ("green", "expected_zap"),
    [
        ("first", "true"),  # The scan of nabla/ was red: a later docs push must replay it.
        ("second", "false"),  # nabla/ was proven green: a docs push needs no scan.
        ("", "true"),  # No green run, or the API failed: scan everything.
        ("f" * 40, "true"),  # Unknown commit: never trusted as a base.
    ],
)
def test_red_scan_stays_due_until_a_green_run(tmp_path: Path, green: str, expected_zap: str) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    shas = {"first": _commit(repo, "README.md"), "second": _commit(repo, "nabla/api/x.txt")}
    head = _commit(repo, "docs/x.md")
    fake = tmp_path / "bin"
    fake.mkdir()
    gh = fake / "gh"
    answer = shas.get(green, green)
    gh.write_text(f"#!/bin/sh\n{f'echo {answer}' if answer else 'exit 1'}\n", encoding="utf-8")
    gh.chmod(0o755)
    steps = yaml.safe_load(MASTER_RED.read_text(encoding="utf-8"))["jobs"]["classify"]["steps"]
    script = next(step["run"] for step in steps if step.get("id") == "impact")
    output = tmp_path / "output"

    subprocess.run(
        ["bash", "-c", script],
        cwd=repo,
        check=True,
        capture_output=True,
        env={
            "PATH": f"{fake}{os.pathsep}{os.environ['PATH']}",
            "EVENT_NAME": "push",
            "TARGET_SHA": head,
            "GITHUB_REPOSITORY": "example/repo",
            "GITHUB_OUTPUT": str(output),
            "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
        },
    )

    assert f"run_zap={expected_zap}" in output.read_text(encoding="utf-8").splitlines()
