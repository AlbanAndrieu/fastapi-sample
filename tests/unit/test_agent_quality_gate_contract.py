"""Contract tests for the agent-first pre-build quality gate."""

from __future__ import annotations

import fcntl
import os
import re
import stat
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_external_github_actions_are_pinned_to_commit_sha() -> None:
    workflow_dir = ROOT / ".github" / "workflows"
    action_ref = re.compile(
        r"^\s*(?:-\s*)?uses:\s*([^\s#]+)",
        re.MULTILINE,
    )
    external_action_count = 0

    for workflow_path in sorted(workflow_dir.glob("*.y*ml")):
        text = workflow_path.read_text(encoding="utf-8")
        for match in action_ref.finditer(text):
            action = match.group(1)
            if action.startswith(("./", "$/")):  # local or self-repository
                continue
            external_action_count += 1
            assert "@" in action, f"{workflow_path}: unversioned action {action}"
            ref = action.rsplit("@", maxsplit=1)[1]
            assert re.fullmatch(r"[0-9a-f]{40}", ref), f"{workflow_path}: action must use immutable SHA: {action}"

    assert external_action_count > 0


def test_dependency_updates_are_explicit_maintenance_not_validation() -> None:
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = [hook for repo in config["repos"] for hook in repo["hooks"]]
    updater = next(hook for hook in hooks if hook["id"] == "pre-commit-update")
    assert updater["stages"] == ["manual"]
    for hook_id in ("prettier", "yamllint", "ruff-check", "bandit"):
        hook = next(hook for hook in hooks if hook["id"] == hook_id)
        assert "stages" not in hook or "pre-commit" in hook["stages"]


def test_prek_runs_read_only_checks_in_parallel_after_sequential_fixers() -> None:
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = [hook for repo in config["repos"] for hook in repo["hooks"]]
    # Fixers keep prek's implicit file-order priority, which must stay below the shared check priority.
    assert len(hooks) < 100
    parallel = {hook["id"] for hook in hooks if "priority" in hook}
    assert {hook["priority"] for hook in hooks if "priority" in hook} == {100}
    fixers = {
        "trailing-whitespace",
        "mixed-line-ending",
        "end-of-file-fixer",
        "add-trailing-comma",
        "pyupgrade",
        "ruff-format",
        "ruff-check",
        "uv-lock",
        "uv-export",
        "shfmt",
        "sqlfluff-fix",
        "biome-check",
        "markdown-toc",
        "prettier",
    }
    assert parallel.isdisjoint(fixers)
    assert {"actionlint", "zizmor", "bandit", "betterleaks", "yamllint", "shell-lint", "pytest-collect"} <= parallel
    assert config["hide_status"] == ["passed", "skipped"]
    # Roadmap P2: one Ruff lint pass (``ruff`` aliases ``ruff-check``) and no placeholder gitlint-ci.
    ids = [hook["id"] for hook in hooks]
    assert "ruff" not in ids and ids.count("ruff-check") == 1
    assert "gitlint-ci" not in ids

    groups = {hook["id"]: set(hook.get("groups", [])) for hook in hooks}
    assert {hook_id for hook_id, names in groups.items() if "workflow" in names} == {
        "actionlint",
        "zizmor",
        "check-github-workflows",
    }
    assert {"detect-private-key", "bandit", "encryption-check", "betterleaks", "zizmor"} <= {hook_id for hook_id, names in groups.items() if "security" in names}
    assert {"pytest-collect", "uv-sync", "uv-export"} <= {hook_id for hook_id, names in groups.items() if "slow" in names}


def test_agent_quality_gate_wraps_tests_and_canonical_gate() -> None:
    gate = ROOT / "scripts" / "agent-quality-gate.sh"
    mode = stat.S_IMODE(gate.stat().st_mode)
    text = gate.read_text(encoding="utf-8")

    assert mode & stat.S_IXUSR
    assert "QG_BASE_STALE" in text
    assert 'source "${SCRIPT_DIR}/ci/quality-git.sh"' in text
    assert "QG_LARGE_DELETION" in text
    assert "Makefile | justfile" in text
    assert "diff-filter=D" in text
    assert "QG_EXEC_BIT" in text
    assert "QG_FIX_NO_PROGRESS" in text
    assert "print_precommit_failure" in text
    assert "Deterministic rewrites are stable" in text
    assert "Last hook diagnostic lines" in text
    assert "DD_TRACE_ENABLED=false" in text
    assert "DD_PROFILING_ENABLED=false" in text
    assert "SENTRY_ENABLED=false" in text
    assert "LOGFIRE_ENABLED=false" in text
    assert "--show-diff-on-failure" not in text
    assert "QG_FIX_NOT_CONVERGED" in text
    assert "QUALITY_FIX_PASSES" in text
    assert 'FIX_PASSES="${QUALITY_FIX_PASSES:-6}"' in text
    assert "maximum pre-commit convergence passes (default: 6, capped at 20)" in text
    assert "worktree_fingerprint" in text
    assert "git hash-object --stdin" in text
    assert "--dependency-mode" in text
    assert "--ci-preflight" in text
    assert 'CI_SCOPE_SCRIPT="${SCRIPT_DIR}/ci-scope.sh"' in text
    assert 'bash "${CI_SCOPE_SCRIPT}" --mode-only' in text
    assert "QG_SCOPE_INVALID" in text
    assert "prek run shfmt" in text
    assert "prek run shell-lint" in text
    assert "prek run bashate" in text
    assert 'uv run pytest -q --disable-warnings --maxfail="${PYTEST_MAXFAIL}" --junit-xml=junit.xml' in text
    assert 'PYTEST_MAXFAIL="${QUALITY_PYTEST_MAXFAIL:-1}"' in text
    assert "quality-gate contract pytest (isolated fail-fast)" in text
    assert "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1" in text
    assert "uv run pytest -q --noconftest" in text
    assert '"${QUALITY_CONTRACT_TESTS[@]}"' in text
    assert "tests/unit/test_agent_quality_gate_contract.py" in text
    assert "tests/unit/test_agent_dependency_mode.py" in text
    assert "tests/unit/test_agent_publication_proof.py" in text
    assert "tests/unit/test_ci_scope.py" in text
    assert "tests/unit/test_ci_performance_budget.py" in text
    assert "tests/unit/test_docs_contract.py" in text
    assert "tests/unit/test_large_deletion_ack_contract.py" in text
    assert "tests/unit/test_agent_adapters_contract.py" in text
    assert "tests/unit/test_workflow_security.py" in text
    assert "documentation relative-link contract" in text
    assert "python3 scripts/check_docs_links.py" in text
    assert "dependency-backed tests are still required" in text
    assert "full_pytest_impact" in text
    assert "quality_contract_impact" in text
    assert "uv run python scripts/check_versions.py" in text
    assert "bash scripts/quality-gate.sh --publish" in text
    assert "modified Python code-size gate" in text
    assert 'run_compact_report "modified Python code-size gate"' in text
    assert "WARNING |Code-size gate:" in text
    assert "uv run python scripts/check_code_size.py" in text
    assert text.index("canonical formatter/linter/security") < text.index(
        "modified Python code-size gate",
    )
    assert text.index("modified Python code-size gate") < text.index(
        "quality-gate contract pytest (isolated fail-fast)",
    )
    assert "Working tree changed after tests" in text
    assert "then run scripts/agent-publish.sh" in text
    assert 'tail -n "${LOG_TAIL}"' in text
    assert "LOG_TAIL=80" in text


def test_pre_push_uses_agent_publication_gate() -> None:
    config = (ROOT / ".pre-commit-pre-push.yaml").read_text(encoding="utf-8")

    assert "entry: bash scripts/agent-publish.sh" in config


def test_python_ci_runs_fast_gate_before_heavy_dependency_sync() -> None:
    workflow = (ROOT / ".github/workflows/python.yml").read_text(encoding="utf-8")

    assert "\n  preflight:\n" in workflow
    assert "Fast deterministic quality gate" in workflow
    assert "Create minimal quality environment" in workflow
    assert "uv venv --python" in workflow
    assert "scripts/check_quality_toolchain.py --prek-version" in workflow
    assert "enable-cache: false" in workflow
    assert 'UV_NO_SYNC: "1"' in workflow
    assert 'SKIP: "uv-sync,uv-lock,uv-export,pytest-collect"' in workflow
    assert "bash scripts/agent-quality-gate.sh --ci-preflight" in workflow
    assert "Classify Python CI scope before dependency bootstrap" in workflow
    assert "bash scripts/ci-scope.sh" in workflow
    assert "maintenance_only: ${{ steps.ci_scope.outputs.maintenance_only }}" in workflow
    assert "application: ${{ steps.ci_scope.outputs.application }}" in workflow
    assert "sast: ${{ steps.ci_scope.outputs.sast }}" in workflow
    assert "build: ${{ steps.ci_scope.outputs.build }}" in workflow
    assert "dependencies: ${{ steps.ci_scope.outputs.dependencies }}" in workflow
    assert "dependency_mode: ${{ steps.ci_scope.outputs.dependency_mode }}" in workflow
    assert "changed_count: ${{ steps.ci_scope.outputs.changed_count }}" in workflow
    assert "steps.ci_scope.outputs.dependency_mode == 'quality'" in workflow
    assert '"pytest<10" "PyYAML>=6.0"' in workflow
    assert "tests/unit/test_agent_dependency_mode.py" in workflow
    assert "tests/unit/test_agent_publication_proof.py" in workflow
    assert "tests/unit/test_ci_scope.py" in workflow
    assert "tests/unit/test_ci_performance_budget.py" in workflow
    assert "Record preflight performance baseline" in workflow
    assert "Record full Python CI performance baseline" in workflow
    assert "bash scripts/ci-performance-budget.sh" in workflow
    assert "needs.preflight.outputs.dependencies == 'true'" in workflow
    assert "application_build_required: ${{ needs.preflight.outputs.build }}" in workflow
    assert workflow.count("if: needs.preflight.outputs.build == 'true'") == 4
    assert "needs.build.outputs.application_build_required == 'true'" in workflow
    assert "Resolve and install locked project dependencies" in workflow
    assert "uv sync --frozen" in workflow
    assert "Run repository pytest suite after dependency sync" in workflow
    assert "bash scripts/ci/run-pytest-bounded.sh full uv run --no-sync pytest" in workflow
    assert workflow.index("Run agent CI preflight before project dependency sync") < workflow.index(
        "Resolve and install locked project dependencies",
    )
    assert workflow.index("Resolve and install locked project dependencies") < workflow.index(
        "Run repository pytest suite after dependency sync",
    )
    assert "workflow_dispatch:" in workflow
    assert "github.event.pull_request.base.sha" in workflow
    assert "format('origin/{0}', github.base_ref)" not in workflow
    assert "'origin/master'" in workflow
    assert "\n    needs: preflight\n" in workflow
    assert "\n    needs: build\n" in workflow
    reusable_condition = "github.event_name != 'pull_request' || github.event.pull_request.draft == false"
    # Required preflight/build run on Draft and Ready; optional integrations,
    # SonarCloud, Docker and MegaLinter still defer until Ready.
    assert workflow.count(reusable_condition) == 5
    assert "if: ${{ always() && !cancelled() }}" in workflow
    assert '[[ "$PREFLIGHT_RESULT" == success ]] || exit 1' in workflow
    assert "Require successful preflight and explicit dependency scope" in workflow
    assert "preflight:\n    if:" not in workflow
    assert "needs.build.outputs.dependencies_required == 'true'" in workflow
    assert workflow.count("Upload test results to Trunk.io") == 1
    assert "actions/cache/restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9" in workflow
    assert "actions/cache/save@55cc8345863c7cc4c66a329aec7e433d2d1c52a9" in workflow
    assert "steps.precommit-cache.outputs.cache-hit != 'true'" in workflow
    assert "path: ~/.cache/prek" in workflow
    assert "Ruff critical checks" not in workflow
    assert "Bandit security report" not in workflow


def test_python_ci_quality_contract_list_matches_agent_gate() -> None:
    gate = (ROOT / "scripts" / "agent-quality-gate.sh").read_text(
        encoding="utf-8",
    )
    workflow = (ROOT / ".github/workflows/python.yml").read_text(
        encoding="utf-8",
    )

    gate_match = re.search(
        r"QUALITY_CONTRACT_TESTS=\(\n(?P<body>.*?)\n\)",
        gate,
        re.DOTALL,
    )
    workflow_match = re.search(
        r"quality_tests=\(\n(?P<body>.*?)\n\s*\)",
        workflow,
        re.DOTALL,
    )

    assert gate_match is not None
    assert workflow_match is not None

    gate_tests = {line.strip() for line in gate_match.group("body").splitlines() if line.strip()}
    workflow_tests = {line.strip() for line in workflow_match.group("body").splitlines() if line.strip()}
    assert workflow_tests == gate_tests


def test_production_smoke_does_not_run_on_every_pr_synchronize() -> None:
    workflow = (ROOT / ".github/workflows/master-smoke.yml").read_text(
        encoding="utf-8",
    )

    assert "types: [opened, ready_for_review]" in workflow
    assert "synchronize" not in workflow.split("jobs:", maxsplit=1)[0]
    assert "github.event.pull_request.draft == false" in workflow


def test_codeql_waits_until_draft_is_ready_and_scopes_python_changes() -> None:
    workflow = (ROOT / ".github/workflows/codeql.yml").read_text(encoding="utf-8")

    assert "types: [opened, synchronize, reopened, ready_for_review]" in workflow
    assert '      - "**/*.py"' in workflow
    assert '      - ".github/workflows/codeql.yml"' in workflow
    assert "docs/**" not in workflow
    assert "github.event.pull_request.draft == false" in workflow


def test_canonical_quality_gate_has_explicit_publication_mode() -> None:
    gate = (ROOT / "scripts" / "quality-gate.sh").read_text(encoding="utf-8")

    assert 'if [[ "${1:-}" == "--publish" ]]' in gate
    assert "Working tree is not clean enough to publish" in gate
    assert "Quality gate passed. Review and commit validated changes before publishing." in gate


def test_mise_exposes_agent_fix_check_and_publish_tasks() -> None:
    config = (ROOT / "mise.toml").read_text(encoding="utf-8")

    assert "[tasks.agent-fix]" in config
    assert "[tasks.agent-quality]" in config
    assert "[tasks.agent-publish]" in config
    assert 'run = "bash scripts/agent-publish.sh"' in config


def test_megalinter_caller_keeps_least_privilege_permissions() -> None:
    workflow = (ROOT / ".github/workflows/python.yml").read_text(encoding="utf-8")
    caller = workflow.split("\n  mega-linter:\n", maxsplit=1)[1]

    assert "contents: read" in caller
    assert "security-events: write" in caller
    assert "pull-requests: write" not in caller
    assert "issues: write" not in caller
    assert "statuses: write" not in caller


def test_release_publishes_immutable_ghcr_image() -> None:
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")

    assert "\n  publish_container:\n" in workflow
    assert "Publish immutable GHCR image" in workflow
    assert "packages: write" in workflow
    assert "ghcr.io/${owner_lc}/fastapi-sample" in workflow
    assert "version_tag=${repository}:${RELEASE_TAG}" in workflow
    assert "latest_tag=${repository}:latest" in workflow
    assert "push: true" in workflow
    assert "cache-from: type=gha,scope=production" in workflow
    assert "cache-to: type=gha,mode=max,scope=production" in workflow


def test_agent_completion_policy_requires_roadmap_accounting() -> None:
    guide = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    roadmap = (ROOT / "docs/engineering-roadmap.md").read_text(encoding="utf-8")
    backlog = (ROOT / "docs/engineering-backlog.md").read_text(encoding="utf-8")
    incidents = (ROOT / "docs/incidents.md").read_text(encoding="utf-8")
    fastapi_cloud_skill = (ROOT / ".agents/skills/fastapi-cloud/SKILL.md").read_text(
        encoding="utf-8",
    )
    homelab_skill = (ROOT / ".agents/skills/homelab-runtime-status/SKILL.md").read_text(
        encoding="utf-8",
    )
    assert "must not declare work complete" in guide.lower()
    assert "known residual" in guide.lower()
    assert "next acceptance proof" in guide.lower()
    assert "docs/engineering-roadmap.md" in guide
    for skill in (fastapi_cloud_skill, homelab_skill):
        assert "completion gate" in skill.lower()
        assert "docs/engineering-roadmap.md" in skill
    # No duplicate backlog: the canonical roadmap tracks only unfinished
    # acceptance, and the historical checklist is linked to immutable Git.
    assert "## P0 —" in roadmap and "## P1 —" in roadmap and "## P2 —" in roadmap
    assert "H05" in roadmap and "H17" in roadmap
    assert "RoutePolicy" in roadmap
    assert "engineering-backlog.md" in roadmap
    assert "ACCEPTED" in roadmap
    assert "64462bf225706dda86ad759b535aa1c9c6e4ff9e" in backlog
    assert len(backlog.encode("utf-8")) < 4000
    assert "## 2026-09" in incidents  # forensic evidence retained outside roadmap


def test_zap_runs_only_post_merge_or_manually_against_production_surfaces() -> None:
    workflow_text = (ROOT / ".github/workflows/security-zap.yml").read_text(encoding="utf-8")
    workflow = yaml.safe_load(workflow_text)
    triggers = workflow_text.split("jobs:", maxsplit=1)[0]
    # TrueNAS (behind Access) and FastAPI Cloud scan in separate jobs since #448.
    truenas_env = workflow["jobs"]["dast_truenas"]["env"]
    cloud_env = workflow["jobs"]["dast_cloud"]["env"]

    assert "pull_request:" not in triggers
    assert "workflow_call:" in triggers
    assert "workflow_dispatch:" in triggers
    assert "127.0.0.1" not in workflow_text
    assert "uvicorn" not in workflow_text
    assert truenas_env["TRUENAS_ROOT_URL"] == "https://fastapi-sample.albandrieu.com/"
    assert truenas_env["TRUENAS_API_URL"] == "https://fastapi-sample.albandrieu.com/api"
    assert truenas_env["TRUENAS_OPENAPI_URL"] == "https://fastapi-sample.albandrieu.com/openapi.json"
    assert cloud_env["CLOUD_API_URL"] == "https://fastapi-sample.fastapicloud.dev/api"
    assert cloud_env["CLOUD_OPENAPI_URL"] == "https://fastapi-sample.fastapicloud.dev/openapi.json"
    # Access headers are built by the scan helper from the environment secrets, never inlined.
    assert workflow["jobs"]["dast_truenas"]["environment"] == "dast-truenas"
    assert "secrets.CF_ACCESS_CLIENT_ID" in workflow_text
    assert "secrets.CF_ACCESS_CLIENT_SECRET" in workflow_text
    assert workflow_text.count("scripts/security/zap_access_scan.py") == 4
    assert "Management APIs for pfSense and TrueNAS are intentionally excluded" in workflow_text
    assert workflow_text.count("fail_action: true") == 2
    assert "zap-web-truenas-root" in workflow_text
    assert "zap-web-truenas-api" in workflow_text
    assert "zap-web-fastapi-cloud-api" in workflow_text
    assert "zap-api-truenas" in workflow_text
    assert "zap-api-fastapi-cloud" in workflow_text


def test_master_red_remediation_is_post_merge_and_deduplicated() -> None:
    workflow = (ROOT / ".github/workflows/master-red-remediation.yml").read_text(
        encoding="utf-8",
    )
    tracker = (ROOT / "scripts/ci/master_red_issue.py").read_text(encoding="utf-8")
    assert "name: Master red remediation" in workflow
    assert "branches: [master]" in workflow
    assert "workflow_dispatch:" in workflow
    for required in (
        "uses: $/.github/workflows/python.yml",
        "uses: $/.github/workflows/master-smoke.yml",
        "uses: $/.github/workflows/codeql.yml",
        "uses: $/.github/workflows/security-zap.yml",
        "needs: [classify, production-smoke]",
        "needs.production-smoke.result == 'success'",
        "needs: [classify, python, production-smoke, codeql, zap]",
        "issues: write",
        "GH_TOKEN: ${{ github.token }}",
        "scripts/ci/master_red_issue.py --apply",
        "Keep red master visible until remediation",
    ):
        assert required in workflow
    for forbidden in (
        "gh issue create",
        "gh pr create",
        "MASTER_REMEDIATION_TOKEN",
        "pull-requests: write",
        "contents: write",
        "remediation/master-red-",
    ):
        assert forbidden not in workflow
    assert "ISSUE = 355" in tracker
    assert "green_streak" in tracker
    assert 'run_number == old["run_number"] + 1' in tracker
    assert "MANUAL_OVERRIDE" in tracker
    assert "issue_fingerprint" in tracker
    assert "manually_modified" in tracker
    assert "closed" in tracker and "reopened" in tracker


def _run_gate(tmp_path: Path, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(ROOT / "scripts/agent-quality-gate.sh")],
        cwd=ROOT,
        env={**os.environ, "QUALITY_GATE_LOCK_DIR": str(tmp_path / "gate.lock"), **env},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_second_agent_gate_in_same_worktree_fails_fast(tmp_path: Path) -> None:
    """Claude Code and Codex must not run the gate concurrently in one checkout."""
    lock = tmp_path / "gate.lock"
    with lock.open("w", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = _run_gate(tmp_path)
        assert result.returncode == 75
        assert "QG_LOCKED: another quality gate" in result.stderr
        assert "separate Git worktree" in result.stderr
        assert lock.exists()


def test_gate_rejects_invalid_pytest_maxfail_before_locking(tmp_path: Path) -> None:
    result = _run_gate(tmp_path, QUALITY_PYTEST_MAXFAIL="all")

    assert result.returncode == 2
    assert "QUALITY_PYTEST_MAXFAIL must be a non-negative integer" in result.stderr
    assert not (tmp_path / "gate.lock").exists()


def test_gate_lock_is_per_worktree_and_released_on_exit() -> None:
    text = (ROOT / "scripts/agent-quality-gate.sh").read_text(encoding="utf-8")
    helper = (ROOT / "scripts/ci/quality-lock.sh").read_text(encoding="utf-8")
    assert "git rev-parse --path-format=absolute --git-path agent-quality-gate.lock" in text
    assert 'quality_lock_run "${GATE_LOCK_DIR}"' in text
    assert "QUALITY_GATE_LOCK_WORKER=1" in text
    assert "unset QUALITY_GATE_LOCK_WORKER" in text
    assert "flock -n -E 75 -o" in helper
    assert "QG_LOCK_LEGACY_DIR" in helper
    assert "QG_STALE_LOCK" not in text


def test_claude_code_and_codex_share_one_policy_and_skill_tree() -> None:
    guide = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "@AGENTS.md" in (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert (ROOT / ".claude/skills").resolve() == (ROOT / ".agents/skills").resolve()
    # Codex truncates project instructions above project_doc_max_bytes (32 KiB by default).
    assert len(guide.encode("utf-8")) < 32 * 1024
    for agent in ("Claude Code", "Codex", "OpenHands"):
        assert agent in guide
    assert "Une worktree Git par agent" in guide
    assert "QG_LOCKED" in guide
    assert "QUALITY_PYTEST_MAXFAIL=0" in guide


def test_shell_lint_does_not_depend_on_agent_debug_environment() -> None:
    """Claude Code exports DEBUG=true; the old remote hook crashed on it."""
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = {hook["id"]: (repo["repo"], hook) for repo in config["repos"] for hook in repo["hooks"]}
    repo, hook = hooks["shell-lint"]
    assert repo == "local"
    assert hook["entry"] == "shellcheck"
    assert hook["language"] == "system"
    assert all("detailyang/pre-commit-shell" not in repo["repo"] for repo in config["repos"])


def test_local_gates_never_rewrite_the_uv_lockfile() -> None:
    # Option b retenue le 21/12/2026 : un index hérité de la workstation (miroir
    # d'entreprise) ne doit jamais faire réécrire uv.lock par une gate locale.
    for script in ("scripts/agent-quality-gate.sh", "scripts/agent-publish.sh"):
        text = (ROOT / script).read_text(encoding="utf-8")
        head = text.split("\n", 8)
        assert 'export UV_FROZEN="${UV_FROZEN:-1}"' in "\n".join(head), script


def test_formatter_toolchain_matches_lock_and_ci() -> None:
    result = subprocess.run(
        ["python3", str(ROOT / "scripts/check_quality_toolchain.py")],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    hooks = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    biome = next(repo for repo in hooks["repos"] if repo["repo"] == "https://github.com/biomejs/pre-commit")
    assert "additional_dependencies" not in biome["hooks"][0]
    gate = (ROOT / "scripts/agent-quality-gate.sh").read_text(encoding="utf-8")
    assert "for hook in add-trailing-comma pyupgrade ruff-check ruff-format biome-check" in gate
    assert "uv run prek run" not in gate
    assert "--installed-prek" in gate


def test_installed_prek_accepts_build_suffix_and_rejects_other_version() -> None:
    script = str(ROOT / "scripts/check_quality_toolchain.py")
    locked = subprocess.run(["python3", script, "--prek-version"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()

    def check(output: str) -> int:
        return subprocess.run(["python3", script, "--installed-prek", output], cwd=ROOT, check=False, capture_output=True).returncode

    assert check(f"prek {locked}") == 0
    assert check(f"prek {locked} (1832213e1 2026-12-07)") == 0
    assert check("prek 0.0.1 (deadbeef 2020-01-01)") != 0
