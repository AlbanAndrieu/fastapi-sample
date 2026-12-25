"""Private, bounded pass accounting; never infer functional progress from a PR or check alone."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
import uuid
from pathlib import Path


def safe_state(path: Path) -> dict | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else None
    except (OSError, ValueError):
        return None


def atomic_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(state, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def pass_class(item: str) -> str:
    if item == "CODE":
        return "DELIVERY"
    if item == "IMPROVEMENT":
        return "IMPROVEMENT"
    if item == "PR_REVIEW":
        return "REVIEW_WAIT"
    return "MAINTENANCE"




def remember_pass(path: Path, sha: str, baseline: str, branch: str, item: str, lane: str, task: tuple[str, str, str] | None, budget: int) -> None:
    atomic_state(
        path,
        {
            "pass_id": uuid.uuid4().hex,
            "start_head": sha,
            "baseline": baseline,
            "branch": branch,
            "item": item,
            "lane": lane,
            "task": list(task) if task else None,
            "started_at": time.time(),
            "budget": budget,
        },
    )


def remaining_seconds(state: dict) -> int | None:
    try:
        return max(0, int(state["budget"] - (time.time() - state["started_at"])))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def functional_tasks(state: dict, branch: str, sha: str, l1: str, root: Path) -> int:
    """Credit only this pass's named closed task, new implementation/test files and exact-HEAD L1."""
    task = state.get("task")
    baseline = state.get("baseline")
    if (
        state.get("item") != "CODE"
        or l1 != "TESTED"
        or not isinstance(task, list)
        or len(task) != 3
        or not all(isinstance(value, str) for value in task)
        or task[0] != branch
        or not isinstance(baseline, str)
        or not re.fullmatch(r"[a-f0-9]{40}", baseline)
        or not re.fullmatch(r"openspec/changes/[a-z0-9-]+/tasks\.md", task[1])
    ):
        return 0
    number = task[2].split(" ", 1)[0]
    if not re.fullmatch(r"\d+(?:\.\d+)*[a-z]?", number):
        return 0
    try:
        def git(*args: str) -> str:
            return subprocess.run(
                ("git", *args),
                cwd=root,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=True,
                timeout=12,
            ).stdout

        git("merge-base", "--is-ancestor", baseline, sha)
        changed = git("diff", "--name-only", f"{baseline}..{sha}").splitlines()
        before = git("show", f"{baseline}:{task[1]}")
        after = git("show", f"{sha}:{task[1]}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0
    marker = re.escape(number)
    opened = re.compile(rf"^[ \t]*- \[ \] {marker} \[CODE\] ", re.M)
    closed = re.compile(rf"^[ \t]*- \[x\] {marker} \[CODE\] ", re.M)
    implementation = any(path.startswith(("nabla/", "scripts/")) and not path.endswith(".md") for path in changed)
    tests = any(path.startswith("tests/") and path.endswith((".py", ".mjs", ".js", ".ts")) for path in changed)
    return int(implementation and tests and bool(opened.search(before)) and bool(closed.search(after)) and not opened.search(after))


def pass_receipt(path: Path, root: Path, sha: str, branch: str, gate_status: dict, ci: str, master: str, item: str, finalize_seconds: int) -> dict:
    state = safe_state(path) or {}
    remaining = remaining_seconds(state)
    kind = pass_class(str(state["item"])) if "item" in state else "UNKNOWN"
    # Ces données viennent uniquement de l'exécutant ; ne jamais déduire le
    # modèle exécuté de la configuration, ni inventer tokens/coût.
    def metadata(name: str) -> str | None:
        value = os.environ.get(name, "")
        return value if re.fullmatch(r"[A-Za-z0-9._:/,-]{1,240}", value) else None

    def tokens(name: str) -> int | None:
        value = os.environ.get(name, "")
        return int(value) if re.fullmatch(r"[0-9]{1,12}", value) else None

    def cost_usd() -> str | None:
        value = os.environ.get("AGENT_PASS_COST_USD", "")
        return value if re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,8})?", value) else None

    if "FAIL" in gate_status.values():
        stop = "GATE_FAIL"
    elif remaining is not None and remaining <= finalize_seconds:
        stop = "BUDGET"
    elif ci == "RED" or master == "RED":
        stop = "CI_RED"
    elif item == "PR_REVIEW":
        stop = "REVIEW_WAIT"
    elif item == "MAINTENANCE_IDLE":
        stop = "NOTHING_TO_DO"
    else:
        stop = "REPORTED" if state else "NO_START_EVIDENCE"
    task = state.get("task")
    task_id = task[0] if isinstance(task, list) and task and isinstance(task[0], str) and re.fullmatch(r"pass/[a-z0-9.-]+", task[0]) else None
    receipt = {
        "pass_id": state.get("pass_id"),
        "head": sha,
        "start_head": state.get("start_head"),
        "class": kind,
        "task_id": task_id,
        "started_at": state.get("started_at"),
        "lane": state.get("lane", "UNKNOWN"),
        "functional_tasks_local_tested": functional_tasks(state, branch, sha, gate_status["l1"], root),
        "remaining_seconds": remaining,
        "elapsed_seconds": None if remaining is None else state["budget"] - remaining,
        "stop_reason": stop,
        "model_reported": metadata("AGENT_PASS_MODEL"),
        "skills_reported": metadata("AGENT_PASS_SKILLS"),
        "input_tokens": tokens("AGENT_PASS_INPUT_TOKENS"),
        "output_tokens": tokens("AGENT_PASS_OUTPUT_TOKENS"),
        "cost_usd_reported": cost_usd(),
        "gates": gate_status,
        "ci": ci,
        "master": master,
    }
    atomic_state(path.with_name("receipt.json"), receipt)
    return receipt
