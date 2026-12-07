"""Static and shell contracts for the portable TrueNAS evidence wrapper."""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "truenas-runtime-evidence.sh"


def test_portable_script_syntax_and_help_from_another_directory(tmp_path: Path) -> None:
    syntax = subprocess.run(
        ["bash", "-n", str(SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert syntax.returncode == 0, syntax.stderr
    help_result = subprocess.run(
        ["bash", str(SCRIPT), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert help_result.returncode == 0, help_result.stderr
    assert "--strict" in help_result.stdout


def test_wrapper_is_bounded_and_does_not_expose_secrets() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert 'dirname -- "${BASH_SOURCE[0]}"' in source
    assert "diagnose-local-runtime-dependencies.py" in source
    assert "--report-only" in source
    assert "docker ps -a" in source
    assert "--max-time 5" in source
    assert "docker logs" not in source
    assert ".Config.Env" not in source
    assert "docker restart" not in source
    assert "docker exec" not in source


def test_vantage_selection_is_documented_and_prevents_local_docker_confusion() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert "--vantage" in source
    assert "workstation" in source
    assert 'if [[ "${vantage}" != truenas ]]' in source
    assert "DOCKER_HOST" in source
    assert "DOCKER_CONTEXT" in source
    assert "ix-postgres-postgres-1" in source
    assert "ix-sentry-sentry-web-1" in source


def test_invalid_vantage_returns_error(tmp_path: Path) -> None:
    result = subprocess.run(
        ["bash", str(SCRIPT), "--vantage", "invalid"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "Invalid vantage" in result.stderr


def test_local_docker_lines_do_not_print_literal_backslash_n() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    for line in source.splitlines():
        if "local %-10s" in line:
            assert r"\\n" not in line
            assert r"\n" in line


def test_http_readiness_distinguishes_non_2xx_from_transport_failure() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert "HTTP responded; readiness not confirmed" in source
    assert "result='unreachable'" in source
    assert "curl_exit=0" in source
    assert "connection failed (curl 7; listener or route)" in source
    assert "timeout (curl 28; origin did not respond)" in source
    assert "missing cached metric is a reconciliation gap" in source
    assert "Pyroscope readiness: recovered at this vantage" in source


def test_dns_only_uses_host_vantage_without_runtime_or_docker() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert "--dns-only" in source
    assert "dns_only=1" in source
    assert "diagnose-homelab-dns.py" in source
    assert '--vantage "${vantage}" --resolver-context --strict' in source
    assert source.index("if ((dns_only)); then") < source.index(
        'if [[ ! -f "${script}" ]]',
    )
    assert source.index("if ((dns_only)); then") < source.index(
        'python3 "${script}" --url "${runtime_url}"',
    )


def test_dns_only_executes_without_api_helper(tmp_path: Path) -> None:
    """DNS check remains usable if the health-board helper is unavailable."""
    repo = tmp_path / "isolated-repo"
    scripts = repo / "scripts"
    scripts.mkdir(parents=True)
    wrapper = scripts / "truenas-runtime-evidence.sh"
    wrapper.write_text(SCRIPT.read_text(encoding="utf-8"), encoding="utf-8")
    dns_script = scripts / "diagnose-homelab-dns.py"
    dns_script.write_text(
        "import sys\nprint('DNS_ONLY_STUB', *sys.argv[1:])\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        ["bash", str(wrapper), "--vantage", "workstation", "--dns-only"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert result.returncode == 0, result.stderr
    assert "DNS_ONLY_STUB --vantage workstation --resolver-context --strict" in result.stdout

    # Normal mode must still fail closed when its API helper is missing.
    normal = subprocess.run(
        ["bash", str(wrapper), "--vantage", "workstation", "--detail"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    assert normal.returncode == 2
    assert "FastAPI diagnostic script not found" in normal.stderr


def test_quick_option_reduces_wait_without_changing_default() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert "wait_seconds=50" in source
    assert "--quick) wait_seconds=8 ;;" in source
    assert '--wait-seconds "${wait_seconds}"' in source
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0


def test_agent_diagnostics_rejects_disconnected_runtime() -> None:
    agent = ROOT / "scripts" / "agent-diagnostics.sh"
    result = subprocess.run(
        ["bash", str(agent), "--runtime"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
        env={"AGENT_EXECUTION_MODE": "offline", "PATH": "/usr/bin:/bin"},
    )
    assert result.returncode == 2
    assert "NOT_RUN" in result.stderr
    assert subprocess.run(["bash", "-n", str(agent)], check=False).returncode == 0
