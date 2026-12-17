"""Promptfoo grader for the coding suite: run the model's pytest file in a sandbox.

PASS when the generated tests pass against the real fastapi-sample module and fail
against a seeded mutant (one realistic regression). The model text is untrusted
code: it runs under bubblewrap with no network, a read-only system, a private
/tmp, its own PID namespace, a 30 s timeout and memory/file-size limits. Nothing from the output is printed.
"""

from __future__ import annotations

import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Private tmpfs mounted inside the bwrap namespace, never the host /tmp.
SANDBOX_TMP = "/tmp"  # nosec B108  # noqa: S108

TIMEOUT_S = 30
CODE_BLOCK = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)


def extract_tests(output: str) -> str | None:
    """Last fenced Python block, else the whole reply when it already looks like tests."""
    blocks = CODE_BLOCK.findall(output or "")
    code = blocks[-1] if blocks else output
    return code if code and "def test" in code else None


def _limits() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1 << 24, 1 << 24))


def run_pytest(module: str, tests: str) -> int | None:
    """pytest exit code in the sandbox (0 pass, 1 failures), None when it cannot run."""
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return None
    python = Path(sys.executable)
    with tempfile.TemporaryDirectory(prefix="nabla-eval-code-") as work:
        Path(work, "target.py").write_text(module, encoding="utf-8")
        Path(work, "test_target.py").write_text(tests, encoding="utf-8")
        binds = []
        # uv relie le venv via un répertoire « cpython-3.13-… » lui-même lien vers
        # l'install exacte : chaque saut doit exister dans le bac à sable.
        hops = set()
        link = python
        while link.is_symlink() and len(hops) < 8:
            link = link.parent / os.readlink(link)
            hops.add(str(link.parent.parent))
        for path in hops | {
            "/usr",
            "/lib",
            "/lib64",
            "/bin",
            "/etc/alternatives",
            sys.prefix,
            sys.base_prefix,
            str(python.resolve().parent.parent),
        }:
            if os.path.exists(path):
                binds += ["--ro-bind", path, path]
        cmd = [
            bwrap,
            *binds,
            "--proc",
            "/proc",
            "--dev",
            "/dev",
            "--tmpfs",
            SANDBOX_TMP,
            "--bind",
            work,
            "/work",
            "--chdir",
            "/work",
            "--unshare-all",
            "--die-with-parent",
            "--new-session",
            "--clearenv",
            "--setenv",
            "PYTHONDONTWRITEBYTECODE",
            "1",
            "--setenv",
            "HOME",
            SANDBOX_TMP,
            "--setenv",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD",
            "1",
            str(python),
            "-I",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "test_target.py",
        ]
        try:
            done = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT_S, preexec_fn=_limits, check=False)  # noqa: S603 - fixed argv, sandboxed
        except subprocess.TimeoutExpired:
            return None
        return done.returncode


def grade(output: str, module: str, mutant: str) -> dict:
    tests = extract_tests(output)
    if tests is None:
        return {"pass": False, "score": 0, "reason": "no pytest code block"}  # nosec B105 - Promptfoo "pass" key
    original = run_pytest(module, tests)
    if original != 0:
        return {"pass": False, "score": 0, "reason": f"tests do not pass on the real module (exit {original})"}  # nosec B105
    killed = run_pytest(mutant, tests)
    return {
        "pass": killed == 1,
        "score": 1 if killed == 1 else 0.5,
        "reason": "mutant killed" if killed == 1 else f"mutant survived (exit {killed})",
    }


def get_assert(output: str, context: dict) -> dict:
    """Promptfoo python assertion entry point."""
    variables = context.get("vars", {})
    return grade(output, variables["module"], variables["mutant"])
