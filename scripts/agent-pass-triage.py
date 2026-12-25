#!/usr/bin/env python3
"""Deterministic, fail-closed agent pass: one item, cached exact-HEAD gates, report.

No third-party packages, shell interpolation, LAN probes or auto-merge; the only GitHub
write is the explicit `claim`/`release` label of a PR.
The worker and its logs live under Git's private administrative directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# One source for owner priorities, repository gates and remote evidence sources.
PASS_LANES = ("auto", "maintenance", "delivery")
DEFAULT_PASS_BUDGET = (
    1440  # aligné sur le cron FastAPI ; réserver la fin aux gates et au rapport
)
FINALIZE_SECONDS = 240
# master-red-remediation.yml re-runs the Python/package, CodeQL and Production Smoke gates after each merge.
REQUIRED_MASTER_RUNS = frozenset(("Master red remediation",))
SKIP_CI_LOOKBACK = 5
REPOSITORY_GATES = {
    "fastapi-sample": {
        "l1": ("just", "test-local-first"),
        "l2": ("bash", "scripts/agent-quality-gate.sh", "--fix"),
        "l3": ("bash", "scripts/agent-publish.sh"),
    },
}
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
# Ordre des chantiers : l'index OpenSpec. Seule une tâche ouverte `[CODE]` est livrable hors ligne ;
# `[OWNER]` et les tâches sans étiquette (recettes runtime) restent ouvertes sans arrêter la passe.
OPENSPEC_INDEX = "openspec/README.md"
CHANGE_LINK = re.compile(r"\]\(changes/([a-z0-9-]+)/tasks\.md\)")
CODE_TASK = re.compile(r"^[ \t]*- \[ \] (\d+(?:\.\d+)*[a-z]?) \[CODE\] (.+)$", re.M)
DECISIONS = (
    "https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/docs/owner-blockers.md"
)
# Une tâche CODE déjà tentée et inchangée passe son tour ; les recettes ne sont jamais
# sélectionnées par une passe autonome, même après expiration du délai.
UNCHANGED_HOURS_ENV = "AGENT_PASS_UNCHANGED_HOURS"
IMPROVEMENT_FOCUS = "refactoring,securite,accessibilite,performance"
DEFAULT_WAIT = "110"  # Tool yieldMs=120000; return before its 120-second ceiling.
WAIT_LIMIT = 1800.0  # A background call may wait for the whole gate (AGENT_PASS_WAIT).
MAX_LOG_LINES = 30


def run(
    args: tuple[str, ...] | list[str], *, timeout: float = 12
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
            "BLOCKED: uncommitted or untracked worktree; commit/review first"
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
        ("gh", "api", f"repos/{GITHUB_REPO}/pulls?state=open&per_page=100")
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


def code_tasks() -> list[tuple[str, str, str]]:
    """(branche, fichier, énoncé) des tâches livrables hors ligne, dans l'ordre de l'index."""
    try:
        index = (ROOT / OPENSPEC_INDEX).read_text(encoding="utf-8")
    except OSError:
        return []
    tasks = []
    for change in dict.fromkeys(CHANGE_LINK.findall(index)):
        path = f"openspec/changes/{change}/tasks.md"
        try:
            text = (ROOT / path).read_text(encoding="utf-8")
        except OSError:
            continue
        tasks += [
            (f"pass/{change}-{number}", path, f"{number} {title}")
            for number, title in CODE_TASK.findall(text)
        ]
    return tasks


def claims() -> dict:
    """Module voisin des réservations, chargé comme le plugin roadmap (le script n'est pas un paquet)."""
    return runpy.run_path(str(Path(__file__).with_name("agent_pass_claims.py")))


def next_code_task(branch: str, *, record: bool = False) -> tuple[str, str, str] | None:
    """Première tâche sans PR ouverte ; une tâche tentée depuis moins de 24 h sans PR passe son tour."""
    tasks = code_tasks()
    if not tasks:
        return None
    prs = gh_json("open_prs")
    if prs is None:
        return None
    current = next((t for t in tasks if t[0] == branch), None)
    taken = {p.get("headRefName") for p in prs}
    reservation = claims()
    ordered = (
        [current, *(task for task in tasks if task != current)] if current else tasks
    )
    for task in ordered:
        # OpenHands (moteur commun) nomme la même tâche `openhands/<changement>-<numéro avec tirets>`.
        key, _, title = task
        other = "openhands/" + key.removeprefix("pass/").replace(".", "-")
        if reservation["task_claimed_by"](key):
            continue
        if task != current and (
            {key, other} & taken or roadmap_choice(key, title, record=False) != key
        ):
            continue
        if record:
            # Ne mémoriser la tentative qu'une fois la réservation réellement acquise.
            # En cas de collision, prendre la prochaine tâche au lieu d'émettre un ITEM sans commande.
            if reservation["claim_task"](key) != 0:
                continue
            roadmap_choice(key, title, record=True)
        return task
    return None


def master_candidates() -> list[str]:
    # Release commits are pushed with [skip ci]; their gates ran on the merge commit just below.
    shas = [git("rev-parse", "origin/master")]
    for _ in range(SKIP_CI_LOOKBACK):
        # Les fusions Dependabot (jeton GitHub) ne déclenchent aucun workflow : on lit le commit dessous.
        subject, author = git("log", "-1", "--format=%s%x00%an", shas[-1]).split(
            "\0", 1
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


def roadmap_choice(item: str, row: str, *, record: bool) -> str:
    """Renvoie IMPROVEMENT si cette ligne exacte a déjà été proposée dans le délai."""
    try:
        hours = float(os.environ.get(UNCHANGED_HOURS_ENV, "24"))
    except ValueError:
        hours = 24.0
    try:
        path = Path(git("rev-parse", "--git-path", "agent-pass-triage"))
    except ValueError:
        return item  # sans registre lisible, la ligne de roadmap reste le travail
    path = (
        path if path.is_absolute() else ROOT / path
    ).resolve() / "roadmap-proposals.json"
    proposals = safe_state(path) or {}
    digest = hashlib.sha256(row.encode("utf-8")).hexdigest()
    now = time.time()
    seen = proposals.get(item)
    if (
        hours > 0
        and isinstance(seen, dict)
        and seen.get("row") == digest
        and isinstance(seen.get("at"), (int, float))
        and 0 <= now - seen["at"] < hours * 3600
    ):
        return "IMPROVEMENT"
    if record:
        proposals[item] = {"row": digest, "at": now}
        atomic_state(path, proposals)
    return item


def selection(branch: str, lane: str = "auto") -> tuple[str, int | None, str]:
    pr, number = pr_state(branch)
    master = master_state()
    if pr == "OPEN":
        return "PR_REVIEW", number, master
    if pr == "DRAFT":
        checks = gh_json("pr_checks", number=number)
        if checks and any(
            str(c.get("bucket", "")).lower() in ("fail", "cancel") for c in checks
        ):
            return "PR_CI_RED", number, master
        return "PR_GATE", number, master
    if pr in ("UNKNOWN", "AMBIGUOUS"):
        return "PR_DISCOVERY_BLOCKED", None, master
    if master != "GREEN":
        # Un rouge connu reste visible et doit être corrigé par la file de maintenance.
        # Une livraison dédiée peut préparer du code isolé, sans prétendre que master est vert.
        if master != "RED" or lane != "delivery":
            return (
                ("MASTER_RED" if master == "RED" else "MASTER_EVIDENCE"),
                None,
                master,
            )
    if lane == "maintenance":
        return "MAINTENANCE_IDLE", None, master
    # Reuse the same facts-only rule as the common engine, rather than a
    # second regex that accepts negative or historical acceptance markers.
    try:
        facts = runpy.run_path(str(ROOT / "scripts/agent_plugins/fastapi_roadmap.py"))[
            "facts"
        ]
        text = (ROOT / "docs/engineering-roadmap.md").read_text(encoding="utf-8")
        fact = facts(text)
    except (OSError, ValueError, KeyError):
        fact = None
    if not fact:
        return "ROADMAP_EVIDENCE", None, master
    # Les portes H05/H17 restent des faits de priorité et de réception, pas des
    # commandes à exécuter. Sans CODE libre, améliorer hors ligne (même après 24 h).
    return ("CODE" if next_code_task(branch) else "IMPROVEMENT"), None, master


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
                ("scripts/agent", "tests/unit/test_agent", ".agents/", "openspec/")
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
            "BLOCKED: workflow edits require manual review outside the agent pass"
        )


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


def pass_path() -> Path:
    path = Path(git("rev-parse", "--git-path", "agent-pass-triage"))
    return (path if path.is_absolute() else ROOT / path).resolve() / "pass.json"


def receipt_module() -> dict:
    return runpy.run_path(str(Path(__file__).with_name("agent_pass_receipt.py")))


def worker(path: Path, sha: str, gate: str) -> int:
    # Detached worker stores completion even if the caller's tool session expires.
    log = path.with_suffix(".log")
    cmd = gate_command(gate)
    # The gates need the mise toolchain (prek, uv); a detached worker does not inherit the activated shell.
    argv = (
        ("mise", "exec", "--", *cmd)
        if (ROOT / "mise.toml").is_file() and shutil.which("mise")
        else cmd
    )
    try:
        with log.open("w", encoding="utf-8") as out:
            done = subprocess.run(
                argv,
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                check=False,
            )
        rc, reason = done.returncode, "process_exit"
    except OSError:
        rc, reason = 127, "tool_unavailable"
    if (
        rc == 75
    ):  # EX_TEMPFAIL: another gate holds the quality lock; forget the run so the next check retries.
        path.unlink(missing_ok=True)
        path.with_suffix(".lock").unlink(missing_ok=True)
        return rc
    atomic_state(
        path,
        {
            "sha": sha,
            "gate": gate,
            "state": "DONE",
            "rc": rc,
            "reason": reason,
            "argv": list(argv),
        },
    )
    return rc


def print_pr_commands(
    item: str, pr: int | None, *, allow_next: bool = True, delivery: bool = False
) -> None:
    print(f"COMMANDE=gh pr checks {pr} --json name,state,bucket")
    if item == "PR_REVIEW":
        print(
            "REGLE=PR Ready en revue : aucune modification, réservation ou conversion en Draft"
        )
        if allow_next and (delivery or pr_ci(pr) == "GREEN"):
            print_next_task()
        return
    for gate in REPOSITORY_GATES["fastapi-sample"]:
        print(f"COMMANDE=python3 scripts/agent-pass-triage.py check --gate {gate}")
    if git("rev-list", "--count", "HEAD..origin/master") != "0":
        print('COMMANDE=git merge -m "chore: sync with master" origin/master')
    if allow_next and item == "PR_GATE" and pr_ci(pr) == "GREEN":
        print_next_task()


def print_next_task() -> None:
    # Uniquement une proposition ; la réservation appartient au start de la
    # prochaine passe. Ne pas consommer une tâche pendant une maintenance.
    task = next_code_task("")
    if task:
        print(f"SUIVANT={task[1]} : {task[2]}")
        print(f"COMMANDE=git switch -c {task[0]} origin/master")
        print("COMMANDE=python3 scripts/agent-pass-triage.py start --lane delivery")
    else:
        print("SUIVANT=IMPROVEMENT (hors ligne, défaut mesuré ou aucun changement)")


def print_code_commands(branch: str, task: tuple[str, str, str], master: str) -> None:
    print(f"TACHE={task[1]} : {task[2]}")
    if branch != task[0]:
        print(f"COMMANDE=git switch -c {task[0]} origin/master")
    print(
        f"REGLE=aucune question : défaut réversible noté dans `## Questions` de la PR, décisions déjà classées dans {DECISIONS} ; runtime absent = NOT_RUN, jamais un arrêt"
    )
    print(
        "REGLE=coder avec un test négatif, cocher la tâche si la part code est complète, committer"
    )
    if master == "RED":
        print(
            "REGLE=master rouge : livraison isolée en Draft ; aucun PASS master ni fusion"
        )
    for gate in REPOSITORY_GATES["fastapi-sample"]:
        print(f"COMMANDE=python3 scripts/agent-pass-triage.py check --gate {gate}")
    print("COMMANDE=python3 scripts/agent-pass-triage.py report")


def start(lane: str = "auto", budget: int = DEFAULT_PASS_BUDGET) -> int:
    sha, branch, _ = snapshot()
    fresh = refresh_base()
    check_guard()
    item, pr, master = selection(branch, lane)
    task = next_code_task(branch, record=True) if item == "CODE" else None
    if item == "CODE" and task is None:
        item = "IMPROVEMENT"
    # Le reçu reste privé à la worktree. Pour une branche CODE issue de master,
    # comparer au point de départ réel de cette branche, pas à une autre PR.
    baseline = git("rev-parse", "origin/master") if task and branch != task[0] else sha
    receipter = receipt_module()
    receipter["remember_pass"](
        pass_path(), sha, baseline, branch, item, lane, task, budget
    )
    print(f"HEAD={sha} BRANCH={branch} MASTER={master}")
    print(
        f"PASS_LANE={lane} PASS_CLASS={receipter['pass_class'](item)} BUDGET_SECONDS={budget} FINALIZE_SECONDS={FINALIZE_SECONDS}"
    )
    if not fresh:
        print("BASE=STALE (git fetch origin master impossible)")
    print(f"ITEM={item}" + (f" PR=#{pr}" if pr else ""))
    if item in ("PR_GATE", "PR_CI_RED", "PR_REVIEW"):
        allow_next = lane != "maintenance" and (
            master == "GREEN" or (lane == "delivery" and master == "RED")
        )
        print_pr_commands(item, pr, allow_next=allow_next, delivery=lane == "delivery")
    elif item == "MAINTENANCE_IDLE":
        print(
            "REGLE=aucun incident CI : fin de maintenance, prochaine passe livraison indépendante"
        )
    elif item == "CODE" and task is not None:
        print_code_commands(branch, task, master)
    elif item in ("MASTER_RED", "MASTER_EVIDENCE"):
        print(
            "COMMANDE=gh run list --branch master --limit 20 --json headSha,status,conclusion,workflowName"
        )
    elif item == "PR_DISCOVERY_BLOCKED":
        print(
            "COMMANDE=gh pr list --state open --json number,title,headRefName,baseRefName,isDraft"
        )
    elif item == "IMPROVEMENT":
        print(f"FOCUS={IMPROVEMENT_FOCUS}")
        print(
            "REGLE=un défaut reproductible ou une mesure justifiant un changement réversible avec test négatif ; sinon aucun changement, aucune PR cosmétique"
        )
        print(
            "REGLE=recettes LAN/SSH/OWNER indisponibles : NOT_RUN, ni demande au propriétaire ni nouvelle tentative ; sélectionner une amélioration hors ligne"
        )
        print("COMMANDE=python3 scripts/agent-pass-triage.py check --gate l1")
        print("COMMANDE=python3 scripts/agent-pass-triage.py report")
    elif item == "ROADMAP_EVIDENCE":
        print("COMMANDE=git show HEAD:docs/engineering-roadmap.md")
    return 0


def spawn_worker(path: Path, lock: Path, sha: str, gate: str) -> None:
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(fd)
        atomic_state(
            path,
            {"sha": sha, "gate": gate, "state": "RUNNING", "started_at": time.time()},
        )
        try:
            process = subprocess.Popen(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "_worker",
                    "--gate",
                    gate,
                    "--sha",
                    sha,
                    "--state-path",
                    str(path),
                ],
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            lock.write_text(str(process.pid), encoding="ascii")
        except OSError:
            atomic_state(path, {"sha": sha, "gate": gate, "state": "DONE", "rc": 127})


def check(gate: str, wait_seconds: float) -> int:
    sha, _, directory = snapshot()
    check_guard()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / (gate + ".json")
    lock = directory / (gate + ".lock")
    state = safe_state(path)
    if state is None:
        spawn_worker(path, lock, sha, gate)
    command = f"python3 scripts/agent-pass-triage.py check --gate {gate}"
    deadline = time.monotonic() + min(WAIT_LIMIT, max(0, wait_seconds))
    while True:
        state = safe_state(path)
        if state and state.get("sha") == sha and state.get("state") == "DONE":
            status = (
                "PASS"
                if state.get("rc") == 0
                else "NOT_RUN"
                if state.get("reason") == "tool_unavailable"
                else "FAIL"
            )
            print(f"GATE={gate} STATE={status} HEAD={sha} EXIT={state.get('rc')}")
            return 0 if status == "PASS" else 1
        if (
            state
            and state.get("state") == "RUNNING"
            and time.time() - float(state.get("started_at", time.time())) > 2
        ):
            try:
                pid = int(lock.read_text(encoding="ascii"))
                os.kill(pid, 0)  # liveness only; never send a terminating signal
            except ProcessLookupError:
                atomic_state(
                    path,
                    {
                        "sha": sha,
                        "gate": gate,
                        "state": "DONE",
                        "rc": 127,
                        "reason": "worker_exited_without_result",
                    },
                )
                continue
            except (OSError, ValueError):
                pass  # lock still being written or process inaccessible
        if time.monotonic() >= deadline:
            print(f"GATE={gate} EN_COURS : relance exactement la même commande")
            print(f"COMMANDE={command}")
            return 0
        time.sleep(min(0.1, deadline - time.monotonic()))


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


def publication(branch: str, number: int | None) -> list[str]:
    """Commandes de publication en Draft ; la preuve runtime absente n'y figure jamais comme condition."""
    try:
        if git("rev-parse", f"origin/{branch}") == git("rev-parse", "HEAD") and number:
            return []
    except ValueError:
        pass  # branche jamais poussée
    commands = ["COMMANDE=git push -u origin HEAD"]
    if number is None:
        commands.append(
            f"COMMANDE=gh api repos/{GITHUB_REPO}/pulls -f title='<type>(<portée>): <sujet>' -f head={shlex.quote(branch)} -f base=master -F draft=true -F body=@<fichier hors du dépôt>",
        )
    return commands


def print_next_action(
    item: str,
    number: int | None,
    master: str,
    ci: str,
    icon: str,
    lane: str,
    gate_status: dict,
) -> None:
    if item == "PR_REVIEW":
        print("NEXT_ACTION=WAIT_REVIEW (PR Ready en lecture seule)")
    elif icon != "✅":
        if ci == "RED" and number:
            print(
                f"NEXT_ACTION=FIX_CI COMMANDE=gh pr checks {number} --json name,state,bucket"
            )
        elif "FAIL" in gate_status.values():
            print(
                "NEXT_ACTION=FIX_GATE; corriger la cause et committer avant un nouveau check"
            )
        elif master == "RED" and lane != "delivery":
            print("NEXT_ACTION=FIX_MASTER_RED")
        elif master == "RED":
            print(
                "MASTER_RED=maintenance indépendante requise ; livraison isolée seulement"
            )


def report(allow_silence: bool) -> int:
    sha, branch, directory = snapshot()
    check_guard()
    state = safe_state(pass_path()) or {}
    lane = state.get("lane", "auto")
    item, number, master = selection(branch, lane if lane in PASS_LANES else "auto")
    gate_status = {}
    for gate in REPOSITORY_GATES["fastapi-sample"]:
        obj = safe_state(directory / (gate + ".json"))
        gate_status[gate] = (
            "TESTED"
            if obj
            and obj.get("sha") == sha
            and obj.get("state") == "DONE"
            and obj.get("rc") == 0
            else "FAIL"
            if obj
            and obj.get("sha") == sha
            and obj.get("state") == "DONE"
            and obj.get("reason") != "tool_unavailable"
            else "NOT_RUN"
        )
    ci = pr_ci(number)
    green = (
        item == "PR_GATE"
        and master == "GREEN"
        and ci == "GREEN"
        and all(v == "TESTED" for v in gate_status.values())
    )
    icon = (
        "✅"
        if green
        else "❌"
        if master == "RED" or ci == "RED" or "FAIL" in gate_status.values()
        else "⏳"
    )
    silence = "YES" if green and allow_silence else "NO"
    print(f"{icon} HEAD={sha} ITEM={item} MASTER={master} CI={ci} SILENCE={silence}")
    try:
        changed = bool(git("diff", "--name-only", "origin/master...HEAD"))
    except ValueError:
        changed = False
    print(
        "CODED="
        + ("CODED" if changed else "NOT_RUN")
        + " TESTED="
        + ("TESTED" if gate_status["l1"] == "TESTED" else "NOT_RUN")
        + " DEPLOYED=NOT_RUN ACCEPTED=NOT_RUN",
    )
    print("GATES=" + json.dumps(gate_status, sort_keys=True))
    receipt = receipt_module()["pass_receipt"](
        pass_path(), ROOT, sha, branch, gate_status, ci, master, item, FINALIZE_SECONDS
    )
    print("PASS_RECEIPT=" + json.dumps(receipt, sort_keys=True))
    if (
        receipt["remaining_seconds"] is not None
        and receipt["remaining_seconds"] <= FINALIZE_SECONDS
    ):
        print(
            "REGLE=réserve de finalisation atteinte : ne pas démarrer une nouvelle tâche ; publier uniquement si autorisé"
        )
    print_next_action(item, number, master, ci, icon, lane, gate_status)
    # Livrer sans attendre : L1 vert, aucune gate rouge. L2/L3 sans outil et recette runtime restent
    # NOT_RUN dans la PR Draft ; la CI requise les rejoue et la fusion reste au propriétaire.
    if (
        item != "PR_REVIEW"
        and changed
        and gate_status["l1"] == "TESTED"
        and "FAIL" not in gate_status.values()
        and (commands := publication(branch, number))
    ):
        print("NEXT_ACTION=PUBLISH_DRAFT")
        print("\n".join(commands))
    print("PREUVE=aucun contrôle distant ne prouve un déploiement ou une réception")
    return 0 if green else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    start_parser = sub.add_parser("start")
    start_parser.add_argument(
        "--lane", choices=PASS_LANES, default=os.environ.get("AGENT_PASS_LANE", "auto")
    )
    start_parser.add_argument(
        "--budget-seconds",
        type=int,
        default=os.environ.get("AGENT_PASS_BUDGET_SECONDS", str(DEFAULT_PASS_BUDGET)),
    )
    route = sub.add_parser(
        "route", help="read-only canonical PT-01/R2 plan; no native fallback"
    )
    route.add_argument("--lane", choices=PASS_LANES, default="auto")
    sub.add_parser("inventory")
    for name in ("claim", "release"):
        cl = sub.add_parser(name)
        cl.add_argument(
            "--key",
            required=True,
            help="numéro de PR ou branche de tâche pass/<changement>-<n°>",
        )
    ch = sub.add_parser("check")
    ch.add_argument(
        "--gate", choices=tuple(REPOSITORY_GATES["fastapi-sample"]), required=True
    )
    ch.add_argument(
        "--wait", type=float, default=os.environ.get("AGENT_PASS_WAIT", DEFAULT_WAIT)
    )
    rep = sub.add_parser("report")
    rep.add_argument("--allow-silence", action="store_true")
    w = sub.add_parser("_worker")
    w.add_argument(
        "--gate", choices=tuple(REPOSITORY_GATES["fastapi-sample"]), required=True
    )
    w.add_argument("--sha", required=True)
    w.add_argument("--state-path", required=True)
    args = parser.parse_args(argv)
    try:
        if os.environ.get(
            "AGENT_PASS_ROUTING", "legacy"
        ) != "legacy" and args.action in ("start", "claim", "release"):
            print("PASS_ROUTING=NOT_RUN LEGACY_WRITER_REFUSED", file=sys.stderr)
            return 2
        if args.action == "route":
            return subprocess.call(
                [
                    "bash",
                    str(ROOT / "scripts/agent-pass-routing.sh"),
                    "plan",
                    str(ROOT),
                    args.lane,
                ],
                cwd=ROOT,
            )
        if args.action == "_worker":
            return worker(Path(args.state_path), args.sha, args.gate)
        if args.action == "inventory":
            return runpy.run_path(
                str(Path(__file__).with_name("agent_pass_inventory.py"))
            )["inventory"](ROOT, git)
        if args.action in ("claim", "release"):
            return claims()["claim"](args.action, args.key)
        if args.action == "start":
            if (
                args.lane not in PASS_LANES
                or not FINALIZE_SECONDS < args.budget_seconds <= 3600
            ):
                raise ValueError(
                    f"invalid lane or budget (must be {FINALIZE_SECONDS + 1}..3600 seconds)"
                )
            return start(args.lane, args.budget_seconds)
        if args.action == "check":
            if not 0 <= args.wait <= WAIT_LIMIT:
                raise ValueError(f"--wait must be 0..{WAIT_LIMIT:.0f}")
            return check(args.gate, args.wait)
        return report(args.allow_silence)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"⛔ {exc}; NOT_RUN; SILENCE=NO", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
