"""La gate de publication (hook pre-push) ignore les variables d'un shell interactif."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "scripts/ci/quality-env.sh"


def _run(tmp_path: Path, extra: dict[str, str]) -> str:
    probe = tmp_path / "probe.sh"
    probe.write_text(
        f'source "{HELPER}"\n'
        'quality_isolated_env_exec "$0" "$@"\n'
        'printf "%s|%s|%s|%s\\n" "${CANARY_FROM_DEV_ENV:-}" "${UV_DEFAULT_INDEX:-}" "${QUALITY_PYTEST_MAXFAIL:-}" "${HOME:-}"\n',
        encoding="utf-8",
    )
    # Simule un shell interactif : le marqueur hérité d'une gate déjà isolée est retiré.
    env = {k: v for k, v in os.environ.items() if k != "QUALITY_ENV_ISOLATED"} | extra
    return subprocess.run(["bash", str(probe)], env=env, capture_output=True, text=True, check=True).stdout.strip()


def test_interactive_variables_are_dropped_and_gate_knobs_kept(tmp_path):
    out = _run(
        tmp_path,
        {
            "CANARY_FROM_DEV_ENV": "pollution",
            "UV_DEFAULT_INDEX": "https://index.invalid/simple",
            "QUALITY_PYTEST_MAXFAIL": "0",
        },
    )
    canary, index, maxfail, home = out.split("|")
    assert (canary, index, maxfail) == ("", "", "0")
    assert home == os.environ["HOME"]


def test_agent_publish_isolates_before_any_gate():
    script = (ROOT / "scripts/agent-publish.sh").read_text(encoding="utf-8")
    isolate = script.index('quality_isolated_env_exec "${SCRIPT_DIR}/agent-publish.sh"')
    assert isolate < script.index("toolchain_fingerprint()")


def test_authorized_proxy_transport_survives_isolation(tmp_path):
    """L'isolation conserve le transport imposé sans réintroduire les index."""
    names = (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "NO_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "no_proxy",
        "TMP",
        "TEMP",
    )
    probe = tmp_path / "transport.sh"
    probe.write_text(
        f'source "{HELPER}"\nquality_isolated_env_exec "$0" "$@"\n' + "\n".join(f'printf "%s\\n" "${{{name}:-}}"' for name in names),
        encoding="utf-8",
    )
    expected = {name: f"transport-test-{name}" for name in names}
    env = {k: v for k, v in os.environ.items() if k != "QUALITY_ENV_ISOLATED"} | expected
    result = subprocess.run(
        ["bash", str(probe)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.splitlines() == list(expected.values())
