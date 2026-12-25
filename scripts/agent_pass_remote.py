"""Remote evidence, exact-HEAD checkout checks and native gate selection for the native compatibility CLI.

No task routing policy, claims, worker, publication or deployment. The canonical
PT-01/R2 execution path does not use this legacy evidence collector.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REPOSITORY_GATES = {
    "fastapi-sample": {
        "l1": ("just", "test-local-first"),
        "l2": ("bash", "scripts/agent-quality-gate.sh", "--fix"),
        "l3": ("bash", "scripts/agent-publish.sh"),
    },
}

# master-red-remediation.yml re-runs the Python/package, CodeQL and Production Smoke gates after each merge.
REQUIRED_MASTER_RUNS = frozenset(("Master red remediation",))
SKIP_CI_LOOKBACK = 5

SOURCES = {
    "open_prs": (
        "gh",
        "pr",
        "list",
        "--state",
        "open",
        "--limit",
        "100",
        "--json",
        "number,title,headRefName,headRefOid,baseRefName,isDraft",
    ),
    "master_runs": (
        "gh",
        "run",
        "list",
        "--branch",
        "master",
        "--limit",
        "20",
        "--json",
        "headSha,status,conclusion,workflowName",
    ),
    "pr_checks": ("gh", "pr", "checks", "{number}", "--json", "name,state,bucket"),
}
# Repli REST : certains exécutants (session cloud, jeton restreint) refusent GraphQL, donc `gh pr`.
GITHUB_REPO = "AlbanAndrieu/fastapi-sample"
CHECK_BUCKETS = {
    "success": "pass",
    "neutral": "skipping",
    "skipped": "skipping",
    "cancelled": "cancel",
    "stale": "pending",
    "pending": "pending",
}


def run(
    args: tuple[str, ...] | list[str],
    *,
    timeout: float = 12,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )


def git(*args: str) -> str:
    result = run(["git", *args])
    if result.returncode:
        raise ValueError(f"git {' '.join(args)}: unavailable")
    return result.stdout.strip()


def snapshot() -> tuple[str, str, Path]:
    sha = git("rev-parse", "HEAD")
    branch = git("branch", "--show-current")
    if (
        not re.fullmatch(r"[a-f0-9]{40}", sha)
        or not branch
        or branch in ("master", "main")
    ):
        raise ValueError("BLOCKED: HEAD must be on a dedicated non-default branch")
    if git("status", "--porcelain", "--untracked-files=normal"):
        raise ValueError(
            "BLOCKED: uncommitted or untracked worktree; commit/review first",
        )
    path = Path(git("rev-parse", "--git-path", "agent-pass-triage"))
    if not path.is_absolute():
        path = ROOT / path
    return sha, branch, path.resolve() / sha


def gh_value(command: tuple[str, ...]) -> object:
    try:
        result = run(command, timeout=12)
        return None if result.returncode else json.loads(result.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def rest_open_prs() -> list[dict] | None:
    pulls = gh_value(
        ("gh", "api", f"repos/{GITHUB_REPO}/pulls?state=open&per_page=100"),
    )
    if not isinstance(pulls, list):
        return None
    try:
        return [
            {
                "number": p["number"],
                "title": p["title"],
                "headRefName": p["head"]["ref"],
                "headRefOid": p["head"]["sha"],
                "baseRefName": p["base"]["ref"],
                "isDraft": p["draft"],
            }
            for p in pulls
        ]
    except (KeyError, TypeError):
        return None


def rest_pr_checks(number: int | None) -> list[dict] | None:
    """Même forme que `gh pr checks` ; toute réponse partielle ou inconnue reste non verte."""
    try:
        pull = gh_value(("gh", "api", f"repos/{GITHUB_REPO}/pulls/{number}"))
        commit = f"repos/{GITHUB_REPO}/commits/{pull['head']['sha']}"  # type: ignore[index]
        runs = gh_value(("gh", "api", f"{commit}/check-runs?per_page=100"))
        legacy = gh_value(("gh", "api", f"{commit}/status?per_page=100"))
        if max(runs["total_count"], legacy["total_count"]) > 100:  # type: ignore[index]
            return None
        states = [
            (c["name"], c["conclusion"] if c["status"] == "completed" else "pending")
            for c in runs["check_runs"]
        ]  # type: ignore[index]
        states += [(c["context"], c["state"]) for c in legacy["statuses"]]  # type: ignore[index]
    except (KeyError, TypeError):
        return None
    return [
        {"name": name, "state": state, "bucket": CHECK_BUCKETS.get(str(state), "fail")}
        for name, state in states
    ]


def gh_json(key: str, *, number: int | None = None) -> list[dict] | None:
    value = gh_value(tuple(part.format(number=number) for part in SOURCES[key]))
    if value is None and key == "open_prs":
        value = rest_open_prs()
    elif value is None and key == "pr_checks":
        value = rest_pr_checks(number)
    return (
        value
        if isinstance(value, list) and all(isinstance(e, dict) for e in value)
        else None
    )


def refresh_base() -> bool:
    """Base périmée = faux diff : le 23/12, la passe se bloquait sur des workflows déjà fusionnés."""
    try:
        return (
            run(("git", "fetch", "--quiet", "origin", "master"), timeout=60).returncode
            == 0
        )
    except (OSError, subprocess.TimeoutExpired):
        return False


def master_candidates() -> list[str]:
    # Release commits are pushed with [skip ci]; their gates ran on the merge commit just below.
    shas = [git("rev-parse", "origin/master")]
    for _ in range(SKIP_CI_LOOKBACK):
        # Les fusions Dependabot (jeton GitHub) ne déclenchent aucun workflow : on lit le commit dessous.
        subject, author = git("log", "-1", "--format=%s%x00%an", shas[-1]).split(
            "\0",
            1,
        )
        if "[skip ci]" not in subject and author != "dependabot[bot]":
            break
        try:
            shas.append(git("rev-parse", shas[-1] + "^"))
        except ValueError:
            break
    return shas


def master_state() -> str:
    try:
        candidates = master_candidates()
    except ValueError:
        return "UNKNOWN"
    runs = gh_json("master_runs")
    if runs is None:
        return "UNKNOWN"
    for sha in candidates:
        # gh liste du plus récent au plus ancien : un run relancé remplace le précédent (souvent annulé).
        latest: dict[str, dict] = {}
        for r in runs:
            if (
                r.get("headSha") == sha
                and str(r.get("workflowName")) in REQUIRED_MASTER_RUNS
            ):
                latest.setdefault(str(r.get("workflowName")), r)
        current = list(latest.values())
        if REQUIRED_MASTER_RUNS.issubset({str(r.get("workflowName")) for r in current}):
            break
    else:
        return "UNKNOWN"
    statuses = {str(r.get("status", "")).lower() for r in current}
    outcomes = {str(r.get("conclusion", "")).lower() for r in current}
    if any(
        v in ("failure", "timed_out", "cancelled", "action_required") for v in outcomes
    ):
        return "RED"
    if any(v != "completed" for v in statuses) or "" in outcomes:
        return "PENDING"
    return "GREEN" if outcomes == {"success"} else "UNKNOWN"


def pr_state(branch: str) -> tuple[str, int | None]:
    prs = gh_json("open_prs")
    if prs is None:
        return "UNKNOWN", None
    sha = git("rev-parse", "HEAD")
    matching = [
        p
        for p in prs
        if p.get("baseRefName") == "master"
        and (p.get("headRefName") == branch or p.get("headRefOid") == sha)
    ]
    if len(matching) != 1 or not isinstance(matching[0].get("number"), int):
        return ("NONE" if not matching else "AMBIGUOUS"), None
    pr = matching[0]
    return ("DRAFT" if pr.get("isDraft") is True else "OPEN"), pr["number"]


def pr_ci(number: int | None) -> str:
    checks = gh_json("pr_checks", number=number) if number is not None else None
    if not checks:
        return "UNKNOWN"
    buckets = {str(c.get("bucket", "")).lower() for c in checks}
    # Décision propriétaire 18/12 : un job optionnel ignoré (`skipping`) est neutre ;
    # il faut au moins un succès et aucun contrôle en attente ou en échec.
    return (
        "RED"
        if buckets & {"fail", "cancel"}
        else "GREEN"
        if buckets - {"skipping"} == {"pass"}
        else "PENDING"
    )


def gate_command(gate: str) -> tuple[str, ...]:
    if gate == "l1":
        changed = git("diff", "--name-only", "origin/master...HEAD").splitlines()
        if changed and all(
            p.startswith("docs/") and p.endswith(".md") for p in changed
        ):
            return ("just", "docs-links")
        ui = any(p.startswith(("nabla/api/assets/", "tests/js/")) for p in changed)
        agent = any(
            p.startswith(
                ("scripts/agent", "tests/unit/test_agent", ".agents/", "openspec/"),
            )
            or p in ("AGENTS.md", "justfile", "docs/engineering-roadmap.md")
            for p in changed
        )
        if ui:
            return (
                ("just", "test-local-first", "ui-quick")
                if agent
                else ("just", "ui-quick")
            )
    return REPOSITORY_GATES["fastapi-sample"][gate]


def check_guard() -> None:
    base = git("rev-parse", "origin/master")
    changed = git("diff", "--name-only", f"{base}...HEAD").splitlines()
    if any(
        p == ".env" or p.startswith(".env.") or p.endswith((".pem", ".key"))
        for p in changed
    ):
        raise ValueError("BLOCKED: secrets-like files included in PR")
    if any(p.startswith(".github/workflows/") for p in changed):
        raise ValueError(
            "BLOCKED: workflow edits require manual review outside the agent pass",
        )
