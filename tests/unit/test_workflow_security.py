"""Security regression tests for GitHub Actions workflow references."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
CODEQL_ACTION_SHA = "cdf488f595d80d6e07e03d4674febd5ab45fa938"
IMMUTABLE_SHA_RE = re.compile(r"[0-9a-f]{40}")


def _workflow_texts() -> list[tuple[Path, str]]:
    return [(path, path.read_text(encoding="utf-8")) for path in sorted(WORKFLOWS.glob("*.yml"))]


def test_codeql_python_uses_consistent_v4_no_build_mode() -> None:
    workflow = (WORKFLOWS / "codeql.yml").read_text(encoding="utf-8")

    assert f"github/codeql-action/init@{CODEQL_ACTION_SHA} # v4.37.9" in workflow
    assert f"github/codeql-action/analyze@{CODEQL_ACTION_SHA} # v4.37.9" in workflow
    assert "build-mode: none" in workflow
    assert "github/codeql-action/autobuild@" not in workflow
    assert "# v3." not in workflow


def test_all_codeql_actions_use_the_same_v4_release() -> None:
    codeql_lines = [line.strip() for _, text in _workflow_texts() for line in text.splitlines() if "uses: github/codeql-action/" in line]

    assert codeql_lines
    for line in codeql_lines:
        assert f"@{CODEQL_ACTION_SHA}" in line
        assert "# v4.37.9" in line


def test_external_workflow_actions_are_pinned_to_immutable_shas() -> None:
    unpinned: list[str] = []
    for path, text in _workflow_texts():
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped.startswith("uses:"):
                continue
            target = stripped.removeprefix("uses:").split("#", maxsplit=1)[0].strip()
            target = target.strip("'\"")
            if target.startswith(("./", "$/")):  # local or self-repository
                continue
            _, separator, ref = target.rpartition("@")
            if not separator or IMMUTABLE_SHA_RE.fullmatch(ref) is None:
                unpinned.append(f"{path.relative_to(ROOT)}: {target}")

    assert not unpinned, "Unpinned GitHub Actions:\n" + "\n".join(unpinned)


def test_renovate_app_token_is_least_privilege_and_checkout_is_hardened() -> None:
    workflow = (WORKFLOWS / "renovate.yml").read_text(encoding="utf-8")
    token_step = workflow.split("- name: Create GitHub App token", maxsplit=1)[1].split(
        "- name: Checkout",
        maxsplit=1,
    )[0]
    checkout = workflow.split("- name: Checkout", maxsplit=1)[1].split(
        "- name: Self-hosted Renovate",
        maxsplit=1,
    )[0]

    expected_permissions = {
        "permission-checks: write",
        "permission-contents: write",
        "permission-issues: write",
        "permission-pull-requests: write",
        "permission-statuses: write",
        "permission-workflows: write",
    }
    assert all(permission in token_step for permission in expected_permissions)
    assert "persist-credentials: false" in checkout


def test_vercel_git_deployments_are_repository_disabled() -> None:
    vercel = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))

    assert vercel["git"]["deploymentEnabled"] is False
    assert not any("vercel" in text.lower() for _, text in _workflow_texts())


def test_dependency_version_updates_are_renovate_only_and_grouped() -> None:
    assert not (ROOT / ".github" / "dependabot.yml").exists()

    renovate = json.loads((ROOT / "renovate.json").read_text(encoding="utf-8"))

    assert renovate["automerge"] is False
    # Budget Renovate du 26/12/2026 : 4 PR/branches, 2 ouvertures/commits par heure.
    assert renovate["prConcurrentLimit"] == 4
    assert renovate["branchConcurrentLimit"] == 4
    assert renovate["prHourlyLimit"] == 2
    assert renovate["commitHourlyLimit"] == 2
    assert renovate["rebaseWhen"] == "conflicted"
    assert renovate["rebaseLabel"] == "rebase"
    assert renovate["minimumReleaseAge"] == "7 days"
    assert renovate["minimumReleaseAgeBehaviour"] == "timestamp-optional"
    assert renovate["internalChecksFilter"] == "strict"
    assert renovate["osvVulnerabilityAlerts"] is False
    assert renovate["vulnerabilityAlerts"]["enabled"] is False
    assert "pre-commit" not in renovate
    assert ":combinePatchMinorReleases" in renovate["extends"]
    assert ":enablePreCommit" in renovate["extends"]
    assert not any(preset.startswith(":enableVulnerabilityAlerts") for preset in renovate["extends"])

    rules = renovate["packageRules"]
    # Décision du propriétaire (16/12/2026) : automerge natif pour les groupes non
    # majeurs uniquement ; majeures, jira et cryptography restent relues à la main.
    assert renovate["platformAutomerge"] is True
    automerged = {rule.get("groupName") for rule in rules if rule.get("automerge") is True}
    assert automerged == {None, "npm runtime dependencies", "npm devDependencies", "automation toolchain", "Docker images"}
    assert rules[0]["matchUpdateTypes"] == ["minor", "patch"]
    assert rules[0]["automerge"] is True
    assert renovate["ignoreTests"] is False
    assert renovate["automergeType"] == "pr"
    for rule in rules:
        if rule.get("automerge") is True:
            assert not {"major", "replacement"} & set(rule.get("matchUpdateTypes", []))

    dev_rule = next(rule for rule in rules if rule.get("groupName") == "npm devDependencies")
    assert dev_rule["matchDepTypes"] == ["devDependencies"]
    assert dev_rule["matchUpdateTypes"] == ["minor", "patch"]
    assert dev_rule["schedule"] == ["* 0-8 1-7 * 1"]
    assert dev_rule["minimumReleaseAge"] == "7 days"

    automation_rule = next(rule for rule in rules if rule.get("groupName") == "automation toolchain")
    assert automation_rule["matchManagers"] == ["github-actions", "pre-commit"]
    assert automation_rule["schedule"] == ["* 0-8 1-7 * 1"]

    docker_rule = next(rule for rule in rules if rule.get("groupName") == "Docker images")
    assert docker_rule["schedule"] == ["* 0-8 * * 1,3,5"]

    quality_rule = next(rule for rule in rules if rule.get("groupName") == "Quality toolchain")
    assert quality_rule["groupSlug"] == "quality-toolchain"
    assert quality_rule["schedule"] == ["* 0-8 * * 1,3,5"]
    assert quality_rule["automerge"] is False
    assert quality_rule["dependencyDashboardApproval"] is True
    assert set(quality_rule["matchPackageNames"]) == {"ruff", "prek", "astral-sh/ruff-pre-commit", "@biomejs/biome", "biomejs/pre-commit"}

    major_rule = next(rule for rule in rules if rule.get("description") == "Require dashboard approval for major updates")
    assert major_rule["matchUpdateTypes"] == ["major", "replacement"]
    assert major_rule["dependencyDashboardApproval"] is True

    lock_maintenance = renovate["lockFileMaintenance"]
    assert lock_maintenance["enabled"] is True
    assert lock_maintenance["automerge"] is True
    assert lock_maintenance["schedule"] == ["* 0-8 1-7 * 1"]


def test_actionlint_and_zizmor_run_in_pre_commit_and_ci_preflight() -> None:
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = {hook["id"]: repo["repo"] for repo in config["repos"] for hook in repo.get("hooks", [])}
    assert hooks["actionlint"] == "https://github.com/rhysd/actionlint"
    assert hooks["zizmor"] == "https://github.com/zizmorcore/zizmor-pre-commit"

    workflow = yaml.safe_load((WORKFLOWS / "python.yml").read_text(encoding="utf-8"))
    runs = [step.get("run", "") for step in workflow["jobs"]["preflight"]["steps"]]
    assert any(".venv/bin/prek run actionlint --all-files" in run for run in runs)
    assert any(".venv/bin/prek run zizmor --all-files" in run for run in runs)

    zizmor = yaml.safe_load((ROOT / ".github" / "zizmor.yml").read_text(encoding="utf-8"))
    assert "self-repository" not in zizmor["rules"]


def test_local_reusable_workflows_use_self_repository_syntax() -> None:
    for path, text in _workflow_texts():
        assert "uses: ./" not in text, path.name
    actionlint = yaml.safe_load((ROOT / ".github" / "actionlint.yaml").read_text(encoding="utf-8"))
    ignores = actionlint["paths"][".github/workflows/**/*.{yml,yaml}"]["ignore"]
    assert any(pattern.startswith('reusable workflow call "\\$/') for pattern in ignores)


def test_pypi_publisher_is_pinned_to_security_fixed_release() -> None:
    """GHSA-5xjx-3w67-w9x9: both trusted publishers must use patched v1.14.3."""
    release = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    patched = "pypa/gh-action-pypi-publish@7245906fb61fa33a13554f9d5fb856fe61758086 # v1.14.3"
    assert release.count("uses: " + patched) == 2
    assert "pypa/gh-action-pypi-publish@dc37677b2e1c63e2034f94d8a5b11f265b73ba33" not in release


def test_every_runner_job_has_a_bounded_execution_budget() -> None:
    """Reusable-workflow callers inherit their callee job timeouts."""
    checked = 0
    for workflow_path, content in _workflow_texts():
        workflow = yaml.safe_load(content)
        for job_name, job in workflow.get("jobs", {}).items():
            if "uses" in job:
                continue  # GitHub disallows timeout-minutes on reusable workflow callers.
            assert "runs-on" in job, f"{workflow_path.name}/{job_name}: no runner"
            budget = job.get("timeout-minutes")
            assert type(budget) is int and 5 <= budget <= 60, f"{workflow_path.name}/{job_name}: timeout-minutes must be 5..60; got {budget!r}"
            checked += 1
    assert checked >= 20


def test_pytest_steps_have_deadlines_and_explicit_failure_evidence() -> None:
    workflow = yaml.safe_load((WORKFLOWS / "python.yml").read_text(encoding="utf-8"))
    preflight = workflow["jobs"]["preflight"]["steps"]
    build = workflow["jobs"]["build"]["steps"]
    audit = next(step for step in preflight if step.get("name", "").startswith("Lint and audit every"))
    assert audit["timeout-minutes"] == 10
    isolated = next(step for step in preflight if step.get("name") == "Run isolated quality-contract tests")
    assert "bash scripts/ci/run-pytest-bounded.sh isolated env PYTEST_DISABLE_PLUGIN_AUTOLOAD=1" in isolated["run"]
    assert "-o faulthandler_timeout=60" in isolated["run"]
    suite = next(step for step in build if step.get("name") == "Run repository pytest suite after dependency sync")
    script = suite["run"]
    assert "bash scripts/ci/run-pytest-bounded.sh full uv run --no-sync pytest" in script
    assert "-vv --durations=10 -o faulthandler_timeout=90" in script
    runner = (ROOT / "scripts/ci/run-pytest-bounded.sh").read_text(encoding="utf-8")
    assert 'budget="12m"' in runner
    assert 'budget="6m"' in runner
    assert "timeout --signal=TERM --kill-after=30s" in runner
    assert "PYTEST_TIMEOUT" in runner
    assert "PYTEST_KILLED" in runner
    assert "tail -n 180" in runner
    assert 'exit "${rc}"' in runner


def test_gnu_timeout_terminates_a_stalled_child() -> None:
    """Behavioral smoke: timeout ends a sleeping process instead of hanging CI."""
    if shutil.which("timeout") is None:
        pytest.skip("GNU timeout is required by Ubuntu CI; not present on this host")
    result = subprocess.run(
        [
            "timeout",
            "--signal=TERM",
            "--kill-after=1s",
            "0.2s",
            sys.executable,
            "-c",
            "import time; time.sleep(5)",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert result.returncode == 124


def test_setup_python_pins_document_exact_verified_tag() -> None:
    """Keep SHA and version comment in agreement so zizmor can audit them."""
    pinned = "actions/setup-python@5fda3b95a4ea91299a34e894583c3862153e4b97 # v7.0.0"
    matches = [line for _, text in _workflow_texts() for line in text.splitlines() if "uses: actions/setup-python@" in line]
    assert len(matches) >= 6
    assert all(pinned in line for line in matches)


def test_every_renovate_config_waits_seven_days_before_adopting_a_release() -> None:
    # Quarantaine supply chain : la config GitLab (automerge plateforme) ne doit pas
    # adopter une version publiée depuis moins de 7 jours, comme renovate.json.
    for path in (ROOT / "renovate.json", ROOT / ".gitlab/renovate.json"):
        config = json.loads(path.read_text(encoding="utf-8"))
        assert config.get("minimumReleaseAge") == "7 days", path


def test_dependabot_auto_merge_uses_the_app_token_not_github_token() -> None:
    # Une fusion par GITHUB_TOKEN ne déclenche aucun workflow push (master sans CI ni release).
    workflow = yaml.safe_load((WORKFLOWS / "dependabot-auto-merge.yml").read_text(encoding="utf-8"))
    steps = workflow["jobs"]["auto-merge"]["steps"]
    merge = next(step for step in steps if "gh pr merge" in step.get("run", ""))

    assert "steps.app_token.outputs.token" in merge["env"]["GH_TOKEN"]
    assert any("create-github-app-token" in step.get("uses", "") for step in steps)
    assert "github.token" not in json.dumps(workflow)
    assert "required_status_checks" in merge["run"]
    assert "--match-head-commit" in merge["run"]


def test_npm_lock_sync_runs_on_package_changes_before_merge() -> None:
    workflow = yaml.safe_load((WORKFLOWS / "npm-lock.yml").read_text(encoding="utf-8"))
    trigger = workflow[True]["pull_request"]  # PyYAML lit la clé `on` comme True.
    runs = [step.get("run", "") for step in workflow["jobs"]["lock-sync"]["steps"]]

    assert {"package.json", "package-lock.json"} <= set(trigger["paths"])
    assert any(run.startswith("npm ci --dry-run") for run in runs)


# Permissions GitHub App figées par workflow : sans `permission-*`, le jeton hériterait
# de toutes les permissions de l'installation (F15/F17, tâche OpenSpec 1.2).
_GITHUB_APP_TOKEN_SCOPES = {
    "dependabot-auto-merge.yml": {"permission-contents": "write", "permission-pull-requests": "write"},
    "semantic-release.yml": {"permission-contents": "write", "permission-issues": "write", "permission-pull-requests": "write"},
    "renovate.yml": {
        "permission-checks": "write",
        "permission-contents": "write",
        "permission-issues": "write",
        "permission-pull-requests": "write",
        "permission-statuses": "write",
        # Renovate met à jour les épingles d'actions dans .github/workflows.
        "permission-workflows": "write",
    },
}


def test_github_app_tokens_request_only_pinned_scopes() -> None:
    seen: dict[str, dict[str, str]] = {}
    for path in sorted(WORKFLOWS.glob("*.y*ml")):
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        for job in (workflow.get("jobs") or {}).values():
            for step in job.get("steps", []):
                if "actions/create-github-app-token@" not in step.get("uses", ""):
                    continue
                inputs = step.get("with") or {}
                scopes = {key: value for key, value in inputs.items() if key.startswith("permission-")}
                assert path.name not in seen, f"{path.name}: un seul jeton GitHub App attendu"
                seen[path.name] = scopes
    assert seen == _GITHUB_APP_TOKEN_SCOPES
