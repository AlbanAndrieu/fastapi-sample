"""Réservations d'items de passe entre sessions et clones (sans dépendance tierce)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

GITHUB_REPO = "AlbanAndrieu/fastapi-sample"


def _run(args: tuple[str, ...], timeout: float) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False, timeout=timeout)


def _gh_json(args: tuple[str, ...]) -> object:
    try:
        done = _run(args, 12)
        return None if done.returncode else json.loads(done.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _read(path: Path) -> dict:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _write(path: Path, record: dict) -> None:
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(record), encoding="utf-8")
    os.replace(tmp, path)


# Réservations (23/12 : trois sessions avaient codé H16 1.2 en parallèle). Une tâche OpenSpec n'a
# pas encore de PR : sa réservation est un fichier partagé par tous les clones de l'hôte. Une PR
# porte le label `claim:<propriétaire>` du moteur commun. Expiration : AGENT_PASS_CLAIM_HOURS (6 h).
CLAIM_PREFIX = "claim:"
CLAIM_HOURS_ENV = "AGENT_PASS_CLAIM_HOURS"


def claim_owner() -> str:
    raw = os.environ.get("PASS_TRIAGE_OWNER") or os.environ.get("AGENT_PASS_OWNER") or os.environ.get("CLAUDE_CODE_HOST_SESSION_ID") or os.uname().nodename
    return re.sub(r"[^A-Za-z0-9_.-]", "-", raw)[:40]


def claim_seconds() -> float:
    return float(os.environ.get(CLAIM_HOURS_ENV) or 6) * 3600


def task_claim_path(key: str) -> Path:
    state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local/state")
    base = Path(os.environ.get("AGENT_PASS_CLAIM_DIR") or Path(state) / "agent-pass-claims")
    return base / "fastapi-sample" / (re.sub(r"[^A-Za-z0-9_.-]", "-", key.removeprefix("pass/")) + ".json")


def task_claimed_by(key: str) -> str:
    """Propriétaire d'une réservation récente par une autre session, sinon ''."""
    raw = _read(task_claim_path(key))
    owner = str(raw.get("owner", ""))
    try:
        fresh = time.time() - float(raw.get("at", 0)) < claim_seconds()
    except (TypeError, ValueError):
        fresh = True  # date illisible : la réservation tient
    return owner if owner and owner != claim_owner() and fresh else ""


def claim_task(key: str) -> int:
    path = task_claim_path(key)
    record = {"owner": claim_owner(), "at": time.time(), "key": key}
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        # O_EXCL : deux sessions qui démarrent ensemble ne gagnent pas toutes les deux.
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
            json.dump(record, out)
    except FileExistsError:
        if owner := task_claimed_by(key):
            print(f"RESERVEE={key} PAR={owner}")
            return 3
        _write(path, record)  # la sienne ou une réservation expirée
    print(f"RESERVATION={key} PAR={record['owner']}")
    return 0


def release_task(key: str) -> int:
    if owner := task_claimed_by(key):
        print(f"RESERVEE={key} PAR={owner}")
        return 3
    task_claim_path(key).unlink(missing_ok=True)
    print(f"LIBERE={key}")
    return 0


def claim_pr(action: str, number: int) -> int:
    """Label `claim:<propriétaire>` du moteur commun ; code 3 = réservée par une autre session."""
    label = CLAIM_PREFIX + claim_owner()
    base = f"repos/{GITHUB_REPO}/issues/{number}/labels"
    if action == "claim":
        pr = _gh_json(("gh", "pr", "view", str(number), "--repo", GITHUB_REPO, "--json", "labels,updatedAt"))
        if not isinstance(pr, dict):
            print(f"RESERVATION=NOT_RUN PR=#{number} illisible")
            return 2
        other = next(
            (n for n in (lb.get("name", "") for lb in pr.get("labels") or []) if n.startswith(CLAIM_PREFIX) and n != label),
            "",
        )
        try:
            updated = datetime.fromisoformat(str(pr.get("updatedAt")).replace("Z", "+00:00")).timestamp()
        except ValueError:
            updated = time.time()
        if other and time.time() - updated < claim_seconds():
            print(f"RESERVEE=#{number} PAR={other.removeprefix(CLAIM_PREFIX)}")
            return 3
        _run(
            (
                "gh",
                "label",
                "create",
                label,
                "--repo",
                GITHUB_REPO,
                "--color",
                "BFD4F2",
                "--force",
                "--description",
                "PR réservée par une session agent",
            ),
            timeout=20,
        )
        cmd: tuple[str, ...] = ("gh", "api", "-X", "POST", base, "-f", f"labels[]={label}")
    else:
        cmd = ("gh", "api", "-X", "DELETE", f"{base}/{label}")
    done = _run(cmd, 20)
    if done.returncode:
        print(f"RESERVATION=NOT_RUN {done.stderr.strip()[-200:]}")
        return 2
    print(f"{'RESERVATION' if action == 'claim' else 'LIBERE'}=#{number} PAR={claim_owner()}")
    return 0


def claim(action: str, key: str) -> int:
    if key.isdigit():
        return claim_pr(action, int(key))
    return claim_task(key) if action == "claim" else release_task(key)
