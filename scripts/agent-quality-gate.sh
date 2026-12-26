#!/usr/bin/env bash
set -euo pipefail
# Les gates ne doivent jamais réécrire uv.lock : un index hérité de l'environnement
# (miroir d'entreprise) re-résoudrait sinon le lock vers des URL internes. Surchargeable.
export UV_FROZEN="${UV_FROZEN:-1}"

ROOT="$(git rev-parse --show-toplevel)"
cd "${ROOT}"
# CI installs prek inside the worktree venv, not the user site. Prefer
# this exact checkout; retain the pip --user fallback without auto-installing.
if [[ -x "${ROOT}/.venv/bin/prek" ]]; then
    export PATH="${ROOT}/.venv/bin:${PATH}"
elif [[ -x "${HOME}/.local/bin/prek" ]]; then
    export PATH="${HOME}/.local/bin:${PATH}"
fi

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
CI_SCOPE_SCRIPT="${SCRIPT_DIR}/ci-scope.sh"

ORIGINAL_ARGS=("$@")
MODE="check"
PUBLISH=false
CI_PREFLIGHT=false
case "${1:-}" in
    --fix)
        MODE="fix"
        shift
        ;;
    --format-changed)
        MODE="format"
        shift
        ;;
    --publish)
        PUBLISH=true
        shift
        ;;
    --ci-preflight)
        PUBLISH=true
        CI_PREFLIGHT=true
        shift
        ;;
    --dependency-mode)
        MODE="dependency"
        shift
        ;;
    -h | --help)
        cat <<'EOF_HELP'
Usage:
  bash scripts/agent-quality-gate.sh [--fix|--format-changed|--publish|--ci-preflight|--dependency-mode]

Modes:
  default            strict validation gate
  --format-changed   apply and verify scoped Python and Biome fixes only (not the full gate)
  --fix              converge deterministic pre-commit rewrites, then validate the editing tree
  --publish          strict gate plus canonical clean-tree publication check
  --ci-preflight     CI-only formatter/linter/security + structural gate before dependency sync
  --dependency-mode  print full, quality, or none for CI dependency provisioning

Environment:
  QUALITY_BASE_REF                 override comparison base
  QUALITY_LOG_TAIL                 failure log lines to print (default: 20, capped at 80)
  QUALITY_FAILURE_LOG_DIR          opt-in directory for full failed-command logs (sensitive)
  QUALITY_FIX_PASSES               maximum pre-commit convergence passes (default: 6, capped at 20)
  QUALITY_ALLOW_LARGE_DELETION=1   acknowledge all intentional large truncations/deletions
  QUALITY_LARGE_DELETION_ACK_FILE  base-scoped acknowledgement file (default: .quality-gate-large-deletions)
  QUALITY_PYTEST_MAXFAIL           pytest --maxfail (default: 1; 0 reports every failure in one run)
  QUALITY_GATE_LOCK_DIR            per-worktree lock FILE (default: <git-dir>/agent-quality-gate.lock)
  QUALITY_STEP_TIMEOUT_SECONDS     deadline per command (default: 900; max 3600)
  QUALITY_PYTEST_TIMEOUT_SECONDS   local pytest deadline (default: 1800; max 3600)
  QUALITY_PRECOMMIT_TIMEOUT_SECONDS pre-commit fix-pass deadline (default: 600; max 3600)
EOF_HELP
        exit 0
        ;;
    "")
        ;;
    *)
        printf '❌ unknown argument: %s\n' "$1" >&2
        exit 2
        ;;
esac

if (($# > 0)); then
    printf '❌ unexpected argument: %s\n' "$1" >&2
    exit 2
fi

if [[ "${CI_PREFLIGHT}" == true && "${CI:-}" != "true" ]]; then
    echo "❌ --ci-preflight is reserved for CI; use --fix or --publish locally." >&2
    exit 2
fi

LOG_TAIL="${QUALITY_LOG_TAIL:-20}"
if ! [[ "${LOG_TAIL}" =~ ^[0-9]+$ ]]; then
    printf '❌ QUALITY_LOG_TAIL must be a non-negative integer\n' >&2
    exit 2
fi
# Strip leading zeroes before decimal arithmetic; bound arbitrarily long values.
LOG_TAIL="${LOG_TAIL#"${LOG_TAIL%%[!0]*}"}"
LOG_TAIL="${LOG_TAIL:-0}"
if (("${#LOG_TAIL}" > 9)); then
    LOG_TAIL=80
else
    LOG_TAIL=$((10#${LOG_TAIL}))
    if ((LOG_TAIL > 80)); then
        LOG_TAIL=80
    fi
fi
FIX_PASSES="${QUALITY_FIX_PASSES:-6}"
if ! [[ "${FIX_PASSES}" =~ ^[0-9]+$ ]]; then
    printf '❌ QUALITY_FIX_PASSES must be a positive integer\n' >&2
    exit 2
fi
FIX_PASSES="${FIX_PASSES#"${FIX_PASSES%%[!0]*}"}"
FIX_PASSES="${FIX_PASSES:-0}"
if [[ "${FIX_PASSES}" == 0 ]]; then
    printf '❌ QUALITY_FIX_PASSES must be a positive integer\n' >&2
    exit 2
fi
if (("${#FIX_PASSES}" > 9)); then
    FIX_PASSES=20
else
    FIX_PASSES=$((10#${FIX_PASSES}))
    if ((FIX_PASSES > 20)); then
        FIX_PASSES=20
    fi
fi
# Use one fail-closed Git comparison-base policy across the trois gates.
# shellcheck source=scripts/ci/quality-git.sh
source "${SCRIPT_DIR}/ci/quality-git.sh"
BASE_REF="$(quality_resolve_base_ref)"

PYTEST_MAXFAIL="${QUALITY_PYTEST_MAXFAIL:-1}"
if ! [[ "${PYTEST_MAXFAIL}" =~ ^[0-9]{1,6}$ ]]; then
    printf '❌ QUALITY_PYTEST_MAXFAIL must be a non-negative integer (0 = report every failure)\n' >&2
    exit 2
fi
PYTEST_MAXFAIL=$((10#${PYTEST_MAXFAIL}))

# The flock parent supervises the gate; its -o option closes the lock FD
# in all workers, so orphaned child processes cannot retain a stale lock.
# shellcheck source=scripts/ci/quality-lock.sh
source "${SCRIPT_DIR}/ci/quality-lock.sh"
# shellcheck source=scripts/ci/quality-timeout.sh
source "${SCRIPT_DIR}/ci/quality-timeout.sh"
GATE_LOCK_DIR="${QUALITY_GATE_LOCK_DIR:-$(git rev-parse --path-format=absolute --git-path agent-quality-gate.lock)}"
if [[ "${MODE}" != "dependency" && "${QUALITY_GATE_LOCK_WORKER:-0}" != "1" ]]; then
    quality_lock_run "${GATE_LOCK_DIR}" env QUALITY_GATE_LOCK_WORKER=1 \
        bash "${SCRIPT_DIR}/agent-quality-gate.sh" "${ORIGINAL_ARGS[@]}"
    exit $?
fi
# Never propagate the worker marker into hooks, subprocesses, or nested gates.
unset QUALITY_GATE_LOCK_WORKER

retain_failure_log() {
    local log="$1"
    if [[ -z "${QUALITY_FAILURE_LOG_DIR:-}" ]]; then
        rm -f -- "${log}"
        return 0
    fi
    local destination
    if [[ -L "${QUALITY_FAILURE_LOG_DIR}" ]]; then
        printf '⚠️ quality failure log directory must not be a symlink\n' >&2
        rm -f -- "${log}"
        return 0
    fi
    # Only create a missing directory: BSD install -d would silently chmod an
    # existing shared directory instead of letting the guard below refuse it.
    if [[ ! -d "${QUALITY_FAILURE_LOG_DIR}" ]] && ! install -d -m 700 -- "${QUALITY_FAILURE_LOG_DIR}"; then
        printf '⚠️ unable to create quality failure log directory\n' >&2
        rm -f -- "${log}"
        return 0
    fi
    # install -d does not reset permissions of an existing directory.
    # stat -c is GNU coreutils; stat -f is the BSD/macOS equivalent.
    local permissions
    permissions="$(stat -c %a -- "${QUALITY_FAILURE_LOG_DIR}" 2>/dev/null ||
        stat -f %Lp -- "${QUALITY_FAILURE_LOG_DIR}" 2>/dev/null)" || permissions=""
    if [[ -z "${permissions}" || $((8#${permissions} & 8#077)) -ne 0 ]]; then
        printf '⚠️ quality failure log directory must be private (mode 0700)\n' >&2
        rm -f -- "${log}"
        return 0
    fi
    # A private mode alone is insufficient if another account owns the directory.
    local owner current_uid
    owner="$(stat -c %u -- "${QUALITY_FAILURE_LOG_DIR}" 2>/dev/null ||
        stat -f %u -- "${QUALITY_FAILURE_LOG_DIR}" 2>/dev/null)" || owner=""
    current_uid="$(id -u)"
    if [[ -z "${owner}" || "${owner}" != "${current_uid}" ]]; then
        printf '⚠️ quality failure log directory must be owned by the current user\n' >&2
        rm -f -- "${log}"
        return 0
    fi
    # BSD mktemp only randomizes trailing Xs, so add the suffix after creation.
    local base
    if base="$(mktemp "${QUALITY_FAILURE_LOG_DIR}/quality-failure.XXXXXXXX")" &&
        destination="${base}.log" &&
        mv -- "${base}" "${destination}" &&
        cp -- "${log}" "${destination}"; then
        printf '   Full failure log: %s\n' "${destination}" >&2
    else
        printf '⚠️ unable to retain full quality failure log\n' >&2
        rm -f -- "${base:-}" "${destination:-}"
    fi
    rm -f -- "${log}"
}

run_compact() {
    local label="$1"
    shift
    local log
    local rc
    log="$(mktemp)"
    local budget="${QUALITY_STEP_TIMEOUT_SECONDS:-900}"
    [[ "${label}" == *pytest* ]] && budget="${QUALITY_PYTEST_TIMEOUT_SECONDS:-1800}"
    if quality_run_bounded "${budget}" "$@" >"${log}" 2>&1; then
        rm -f "${log}"
        printf '✅ %s\n' "${label}"
        return 0
    else
        rc=$?
    fi
    printf '❌ %s\n' "${label}" >&2
    tail -n "${LOG_TAIL}" "${log}" >&2 || true
    retain_failure_log "${log}"
    return "${rc}"
}

run_compact_report() {
    local label="$1"
    shift
    local log
    local rc
    log="$(mktemp)"
    local budget="${QUALITY_STEP_TIMEOUT_SECONDS:-900}"
    [[ "${label}" == *pytest* ]] && budget="${QUALITY_PYTEST_TIMEOUT_SECONDS:-1800}"
    if quality_run_bounded "${budget}" "$@" >"${log}" 2>&1; then
        grep -E '^(WARNING |Code-size gate:)' "${log}" || true
        rm -f "${log}"
        printf '✅ %s\n' "${label}"
        return 0
    else
        rc=$?
    fi
    printf '❌ %s\n' "${label}" >&2
    tail -n "${LOG_TAIL}" "${log}" >&2 || true
    retain_failure_log "${log}"
    return "${rc}"
}
print_precommit_failure() {
    local log="$1"
    local summary

    summary="$(
        grep -E '(^.*\.{2,}(Failed|Skipped)$|^- hook id:|^- exit code:|^- files were modified by this hook)' "${log}" |
            tail -n 20 || true
    )"
    if [[ -n "${summary}" ]]; then
        printf '%s\n' "${summary}" >&2
        echo "   Last hook diagnostic lines:" >&2
        tail -n 20 "${log}" >&2 || true
        return 0
    fi

    tail -n "${LOG_TAIL}" "${log}" >&2 || true
}

collect_changed_files() {
    {
        if [[ "${BASE_REF}" != "HEAD" ]] && git rev-parse --verify "${BASE_REF}^{commit}" >/dev/null 2>&1; then
            git diff --name-only --diff-filter=ACMR "${BASE_REF}...HEAD"
        fi
        git diff --name-only --diff-filter=ACMR
        git diff --cached --name-only --diff-filter=ACMR
        git ls-files --others --exclude-standard
    } |
        awk 'NF' |
        sort -u |
        while IFS= read -r file; do
            [[ -f "${file}" ]] && printf '%s\n' "${file}"
        done
}

# macOS ships bash 3.2, which has no mapfile (Compatibility tests, macos-latest).
load_changed_files() {
    local path
    CHANGED_FILES=()
    while IFS= read -r path; do
        CHANGED_FILES+=("${path}")
    done < <(collect_changed_files)
}
load_deleted_files() {
    local path
    DELETED_FILES=()
    while IFS= read -r path; do
        DELETED_FILES+=("${path}")
    done < <(collect_deleted_files)
}

load_changed_files

collect_deleted_files() {
    {
        if [[ "${BASE_REF}" != "HEAD" ]] && git rev-parse --verify "${BASE_REF}^{commit}" >/dev/null 2>&1; then
            git diff --name-only --diff-filter=D "${BASE_REF}...HEAD"
        fi
        git diff --name-only --diff-filter=D
        git diff --cached --name-only --diff-filter=D
    } |
        awk 'NF' |
        sort -u
}

load_deleted_files

full_pytest_impact=false
quality_contract_impact=false
dependency_mode="none"
classify_test_impact() {
    dependency_mode="$(
        QUALITY_BASE_REF="${BASE_REF}" bash "${CI_SCOPE_SCRIPT}" --mode-only
    )"
    full_pytest_impact=false
    quality_contract_impact=false
    case "${dependency_mode}" in
        full)
            full_pytest_impact=true
            ;;
        quality)
            quality_contract_impact=true
            ;;
        none)
            ;;
        *)
            printf '❌ QG_SCOPE_INVALID: unexpected CI scope %s\n' \
                "${dependency_mode}" >&2
            return 1
            ;;
    esac
}

classify_test_impact
if [[ "${MODE}" == "dependency" ]]; then
    printf '%s\n' "${dependency_mode}"
    exit 0
fi

worktree_fingerprint() {
    {
        git diff --no-ext-diff --binary
        git diff --cached --no-ext-diff --binary
        while IFS= read -r file; do
            printf '%s\n' "${file}"
            git hash-object -- "${file}"
        done < <(git ls-files --others --exclude-standard | sort)
    } | git hash-object --stdin
}

command -v uv >/dev/null 2>&1 || {
    echo "❌ uv is required" >&2
    exit 1
}

# Check presence of prek (via pip user)
if ! command -v prek >/dev/null 2>&1; then
    echo "❌ prek absent. Install the pinned toolchain from uv.lock."
    exit 2
fi

python3 scripts/check_quality_toolchain.py --installed-prek "$(prek --version)"

agent_gate_changed=false
for file in "${CHANGED_FILES[@]}"; do
    if [[ "${file}" == "scripts/agent-quality-gate.sh" ]]; then
        agent_gate_changed=true
        break
    fi
done

if [[ "${MODE}" != "fix" && "${MODE}" != "format" && "${agent_gate_changed}" == true ]]; then
    run_compact "agent gate shell formatting" \
        prek run shfmt --files scripts/agent-quality-gate.sh
    run_compact "agent gate shell lint" \
        prek run shell-lint --files scripts/agent-quality-gate.sh
    run_compact "agent gate shell style" \
        prek run bashate --files scripts/agent-quality-gate.sh
fi

converge_precommit_fixes() {
    if ((${#CHANGED_FILES[@]} == 0)); then
        echo "✅ no changed files require deterministic fixes"
        return 0
    fi

    local pass rc log before after
    for ((pass = 1; pass <= FIX_PASSES; pass++)); do
        before="$(worktree_fingerprint)"
        log="$(mktemp)"
        set +e
        quality_run_bounded "${QUALITY_PRECOMMIT_TIMEOUT_SECONDS:-600}" \
            env PREK_COLOR=never prek run --hook-stage pre-commit \
            --files "${CHANGED_FILES[@]}" >"${log}" 2>&1
        rc=$?
        set -e
        if ((rc == 124 || rc == 137)); then
            printf '❌ QG_FIX_INTERRUPTED: pre-commit did not finish (exit %d).\n' "${rc}" >&2
            print_precommit_failure "${log}"
            rm -f "${log}"
            return "${rc}"
        fi
        after="$(worktree_fingerprint)"

        if ((rc == 0)); then
            rm -f "${log}"
            printf '✅ deterministic pre-commit fix converged in %d pass(es)\n' "${pass}"
            return 0
        fi

        if [[ "${before}" == "${after}" ]]; then
            printf '❌ QG_FIX_NO_PROGRESS: pre-commit failed without changing the tree on pass %d\n' "${pass}" >&2
            echo "   Deterministic rewrites are stable; a non-fixing validation hook still fails." >&2
            print_precommit_failure "${log}"
            rm -f "${log}"
            return "${rc}"
        fi

        printf '🔧 pre-commit pass %d/%d modified files; retrying on the rewritten tree\n' \
            "${pass}" "${FIX_PASSES}"
        if ((pass == FIX_PASSES)); then
            printf '❌ QG_FIX_NOT_CONVERGED: deterministic fixes still change files after %d passes\n' \
                "${FIX_PASSES}" >&2
            print_precommit_failure "${log}"
            rm -f "${log}"
            return "${rc}"
        fi
        rm -f "${log}"
        load_changed_files
    done
}

# Run formatters in CI order even when an earlier hook rewrites files. A second
# invocation must be clean; the full gate still validates every other hook.
format_changed() {
    if ((${#CHANGED_FILES[@]} == 0)); then
        return 0
    fi
    local hook before after rc changed=false
    for hook in add-trailing-comma pyupgrade ruff-check ruff-format biome-check; do
        before="$(worktree_fingerprint)"
        rc=0
        quality_run_bounded "${QUALITY_PRECOMMIT_TIMEOUT_SECONDS:-600}" \
            prek run "${hook}" --hook-stage pre-commit --files "${CHANGED_FILES[@]}" || rc=$?
        after="$(worktree_fingerprint)"
        if [[ "${before}" != "${after}" ]]; then
            changed=true
        fi
        if ((rc != 0)); then
            if ((rc != 1)) || [[ "${before}" == "${after}" ]]; then
                return "${rc}"
            fi
        fi
    done
    if [[ "${changed}" == false ]]; then
        return 0
    fi
    for hook in add-trailing-comma pyupgrade ruff-check ruff-format biome-check; do
        before="$(worktree_fingerprint)"
        run_compact "verify ${hook}" prek run "${hook}" --hook-stage pre-commit --files "${CHANGED_FILES[@]}"
        if [[ "${before}" != "$(worktree_fingerprint)" ]]; then
            echo "❌ formatter did not converge: ${hook}" >&2
            return 1
        fi
    done
}

if [[ "${MODE}" == "format" || "${MODE}" == "fix" ]]; then
    format_changed
    if [[ "${MODE}" == "format" ]]; then
        exit 0
    fi
fi
if [[ "${MODE}" == "fix" ]]; then
    converge_precommit_fixes
    load_changed_files
    load_deleted_files
    full_pytest_impact=false
    quality_contract_impact=false
    classify_test_impact
fi

if [[ "${BASE_REF}" != "HEAD" ]]; then
    if ! git rev-parse --verify "${BASE_REF}^{commit}" >/dev/null 2>&1; then
        printf '❌ QG_BASE_MISSING: comparison base %s is unavailable\n' "${BASE_REF}" >&2
        exit 1
    fi
    if ! git merge-base --is-ancestor "${BASE_REF}" HEAD; then
        printf '❌ QG_BASE_STALE: HEAD does not contain %s; update/rebase before publishing\n' "${BASE_REF}" >&2
        exit 1
    fi
    printf '✅ branch contains comparison base %s\n' "${BASE_REF}"
fi

LARGE_DELETION_ACK_FILE="${QUALITY_LARGE_DELETION_ACK_FILE:-.quality-gate-large-deletions}"
BASE_SHA=""
large_deletion_ack_file_changed=false
if [[ "${BASE_REF}" != "HEAD" ]]; then
    BASE_SHA="$(git rev-parse "${BASE_REF}^{commit}")"
fi
if [[ -n "${BASE_SHA}" && -f "${LARGE_DELETION_ACK_FILE}" ]]; then
    if ! git diff --quiet "${BASE_REF}" -- "${LARGE_DELETION_ACK_FILE}"; then
        large_deletion_ack_file_changed=true
    fi
fi

is_large_deletion_acknowledged() {
    local file="$1"
    if [[ "${QUALITY_ALLOW_LARGE_DELETION:-0}" == "1" ]]; then
        return 0
    fi
    if [[ "${large_deletion_ack_file_changed}" != true || -z "${BASE_SHA}" ]]; then
        return 1
    fi
    grep -Fxq -- "${BASE_SHA} ${file}" "${LARGE_DELETION_ACK_FILE}"
}

large_deletion_failed=0
if [[ "${BASE_REF}" != "HEAD" ]]; then
    for file in "${CHANGED_FILES[@]}"; do
        case "${file}" in
            uv.lock | Pipfile.lock | package-lock.json | trivy-sbom.json)
                continue
                ;;
            *.md | *.py | *.sh | *.js | *.mjs | *.css | *.yml | *.yaml | *.json | *.toml | Dockerfile* | Makefile | justfile)
                ;;
            *)
                continue
                ;;
        esac
        git cat-file -e "${BASE_REF}:${file}" 2>/dev/null || continue
        base_lines="$(git show "${BASE_REF}:${file}" | wc -l | tr -d ' ')"
        current_lines="$(wc -l <"${file}" | tr -d ' ')"
        if ((base_lines < 200 || current_lines >= base_lines)); then
            continue
        fi
        deleted_lines=$((base_lines - current_lines))
        deleted_percent=$((deleted_lines * 100 / base_lines))
        if ((deleted_lines >= 100 && deleted_percent >= 40)); then
            if is_large_deletion_acknowledged "${file}"; then
                printf '⚠️ QG_LARGE_DELETION_ACK: %s lost %d/%d lines (%d%%); reviewed path acknowledged by %s\n' \
                    "${file}" "${deleted_lines}" "${base_lines}" "${deleted_percent}" "${LARGE_DELETION_ACK_FILE}"
            else
                printf '❌ QG_LARGE_DELETION: %s lost %d/%d lines (%d%%); review it and add the exact path to a changed %s, or set QUALITY_ALLOW_LARGE_DELETION=1 for an explicit global override\n' \
                    "${file}" "${deleted_lines}" "${base_lines}" "${deleted_percent}" "${LARGE_DELETION_ACK_FILE}" >&2
                large_deletion_failed=1
            fi
        fi
    done

    for file in "${DELETED_FILES[@]}"; do
        case "${file}" in
            uv.lock | Pipfile.lock | package-lock.json | trivy-sbom.json)
                continue
                ;;
            *.md | *.py | *.sh | *.js | *.mjs | *.css | *.yml | *.yaml | *.json | *.toml | Dockerfile* | Makefile | justfile)
                ;;
            *)
                continue
                ;;
        esac
        git cat-file -e "${BASE_REF}:${file}" 2>/dev/null || continue
        base_lines="$(git show "${BASE_REF}:${file}" | wc -l | tr -d ' ')"
        if ((base_lines >= 200)); then
            if is_large_deletion_acknowledged "${file}"; then
                printf '⚠️ QG_LARGE_DELETION_ACK: %s was deleted (%d lines); reviewed path acknowledged by %s\n' \
                    "${file}" "${base_lines}" "${LARGE_DELETION_ACK_FILE}"
            else
                printf '❌ QG_LARGE_DELETION: %s was deleted (%d lines); review it and add the exact path to a changed %s, or set QUALITY_ALLOW_LARGE_DELETION=1 for an explicit global override\n' \
                    "${file}" "${base_lines}" "${LARGE_DELETION_ACK_FILE}" >&2
                large_deletion_failed=1
            fi
        fi
    done
fi
if ((large_deletion_failed != 0)); then
    exit 1
fi
printf '✅ destructive-diff guard\n'

exec_bit_failed=0
for file in "${CHANGED_FILES[@]}"; do
    IFS= read -r first_line <"${file}" || true
    [[ "${first_line:-}" == '#!'* ]] || continue
    if git ls-files --error-unmatch -- "${file}" >/dev/null 2>&1; then
        mode="$(git ls-files --stage -- "${file}" | awk 'NR == 1 {print $1}')"
        if [[ "${mode}" != "100755" ]]; then
            printf '❌ QG_EXEC_BIT: %s has a shebang but Git mode is %s; run git add --chmod=+x %q\n' \
                "${file}" "${mode:-unknown}" "${file}" >&2
            exec_bit_failed=1
        fi
    elif [[ ! -x "${file}" ]]; then
        printf '❌ QG_EXEC_BIT: untracked %s has a shebang but is not executable\n' "${file}" >&2
        exec_bit_failed=1
    fi
done
if ((exec_bit_failed != 0)); then
    exit 1
fi
printf '✅ executable-script contract\n'

if [[ "${PUBLISH}" == true ]]; then
    run_compact "canonical formatter/linter/security publication gate" \
        bash scripts/quality-gate.sh --publish
else
    run_compact "canonical formatter/linter/security gate" \
        bash scripts/quality-gate.sh
fi

CHANGED_MARKDOWN=()
CHANGED_PYTHON=()
for file in "${CHANGED_FILES[@]}"; do
    [[ "${file}" == *.md ]] && CHANGED_MARKDOWN+=("${file}")
    [[ "${file}" == *.py ]] && CHANGED_PYTHON+=("${file}")
done
if ((${#CHANGED_MARKDOWN[@]} > 0)); then
    run_compact "documentation relative-link contract" \
        python3 scripts/check_docs_links.py "${CHANGED_MARKDOWN[@]}"
fi
if ((${#CHANGED_PYTHON[@]} > 0)); then
    run_compact_report "modified Python code-size gate" \
        uv run python scripts/check_code_size.py \
        --baseline-ref "${BASE_REF}" "${CHANGED_PYTHON[@]}"
fi

run_compact "release/version contract" uv run python scripts/check_versions.py

QUALITY_CONTRACT_TESTS=(
    tests/unit/test_agent_quality_gate_contract.py
    tests/unit/test_agent_dependency_mode.py
    tests/unit/test_agent_publication_proof.py
    tests/unit/test_ci_scope.py
    tests/unit/test_ci_performance_budget.py
    tests/unit/test_docs_contract.py
    tests/unit/test_large_deletion_ack_contract.py
    tests/unit/test_agent_adapters_contract.py
    tests/unit/test_workflow_security.py
    tests/unit/test_ci_pytest_bounded.py
    tests/unit/test_quality_lock_timeout.py
)

if [[ "${CI_PREFLIGHT}" == true ]]; then
    echo "✅ pytest deferred by CI preflight; dependency-backed tests are still required."
elif [[ "${full_pytest_impact}" == true ]]; then
    run_compact "mypy type check (nabla)" uv run mypy nabla
    run_compact "repository pytest suite (fail-fast)" \
        env DD_TRACE_ENABLED=false DD_PROFILING_ENABLED=false \
        SENTRY_ENABLED=false SENTRY_DSN= SENTRY_LOCAL_DSN= \
        LOGFIRE_ENABLED=false LOGFIRE_TOKEN= DATADOG_ENABLED=false \
        uv run pytest -q --disable-warnings --maxfail="${PYTEST_MAXFAIL}" --junit-xml=junit.xml
elif [[ "${quality_contract_impact}" == true ]]; then
    run_compact "quality-gate contract pytest (isolated fail-fast)" \
        env PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run pytest -q --noconftest \
        --disable-warnings --maxfail="${PYTEST_MAXFAIL}" --junit-xml=junit.xml \
        "${QUALITY_CONTRACT_TESTS[@]}"
else
    echo "✅ pytest skipped: no Python/runtime/test or quality-gate contract impact"
fi

if [[ "${CI_PREFLIGHT}" == true ]]; then
    STATUS="$(git status --short)"
    if [[ -n "${STATUS}" ]]; then
        echo "❌ Working tree changed during CI preflight; commit deterministic fixes before pushing." >&2
        printf '%s\n' "${STATUS}" >&2
        exit 1
    fi
    echo "✅ Agent CI preflight passed; dependency-backed tests are still required before merge."
elif [[ "${PUBLISH}" == true ]]; then
    STATUS="$(git status --short)"
    if [[ -n "${STATUS}" ]]; then
        echo "❌ Working tree changed after tests; review generated output before publishing." >&2
        printf '%s\n' "${STATUS}" >&2
        exit 1
    fi
    echo "✅ Agent publication gate passed; repository is clean and safe to publish."
elif [[ "${MODE}" == "fix" ]]; then
    echo "✅ Agent fix + validation gate passed. Review the final diff, commit once, then run scripts/agent-publish.sh."
else
    echo "✅ Agent quality gate passed."
fi
