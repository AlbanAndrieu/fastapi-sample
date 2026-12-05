#!/usr/bin/env python3
"""Facts-only H05/H17 adapter for the shared pass-triage engine.

No Git, filesystem, network, command execution or report/publication API.
The engine supplies the committed roadmap and exact SHA/base over stdin.
"""
import json
import re
import sys

SCHEMA = "pass-triage-plugin/v1"
PLUGIN = "fastapi-roadmap-v1"
REPO = "fastapi-sample"
SOURCE = "docs/engineering-roadmap.md"
MAX_INPUT = 65_536
PRIMARY = re.compile(r"^\|\s*\*{0,2}(H05|H17)\b")


def facts(text: str) -> tuple[str, dict[str, int]] | None:
    """Only primary rows of the P0 backlog count; missing/ambiguous rows block."""
    rows: dict[str, tuple[int, str]] = {}
    in_p0 = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            in_p0 = line.startswith("## P0 —")
        match = PRIMARY.match(line) if in_p0 else None
        if not match:
            continue
        item = match[1]
        if item in rows:
            return None
        cells = line.strip().strip("|").split("|")
        if len(cells) < 3:
            return None
        rows[item] = (number, cells[1].strip().replace("**", "").replace("`", ""))
    if set(rows) != {"H05", "H17"} or rows["H05"][0] >= rows["H17"][0]:
        return None
    # Unlike a loose substring search, this cannot accept "NOT ACCEPTED",
    # a cross-reference, or a historical status in the acceptance column.
    accepted = rows["H05"][1] == "ACCEPTED"
    return ("H17" if accepted else "H05"), {key: value[0] for key, value in rows.items()}


def response(request: dict) -> dict:
    keys = {"schema", "plugin", "repo", "phase", "head", "base", "mode", "sources"}
    if (
        set(request) != keys
        or request["schema"] != SCHEMA
        or request["plugin"] != PLUGIN
        or request["repo"] != REPO
        or request["phase"] not in ("collect", "validate", "evidence")
        or request["mode"] != "offline"
        or not all(isinstance(request[k], str) and re.fullmatch(r"[a-f0-9]{40}", request[k])
                   for k in ("head", "base"))
        or not isinstance(request["sources"], dict)
        or set(request["sources"]) != {SOURCE}
        or not isinstance(request["sources"][SOURCE], str)
    ):
        raise ValueError("invalid input")
    phase = request["phase"]
    result = {key: request[key] for key in ("schema", "plugin", "repo", "phase", "head", "base")}
    result.update(status="BLOCKED", candidates=[], checks=[])
    fact = facts(request["sources"][SOURCE])
    if not fact:
        return result
    item, lines = fact
    result["status"] = "PASS"
    if phase == "collect":
        result["candidates"] = [
            {"id": item, "source": SOURCE, "line": lines[item], "command_id": "inspect-roadmap"}
        ]
    else:
        result["checks"] = [
            {"id": "priority-order" if phase == "validate" else "roadmap-source",
             "status": "PASS", "source": SOURCE, "line": lines[item]}
        ]
    return result


def main() -> int:
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT + 1)
        if len(raw) > MAX_INPUT:
            return 2
        request = json.loads(raw)
        if not isinstance(request, dict):
            return 2
        print(json.dumps(response(request), ensure_ascii=True))
        return 0
    except (ValueError, TypeError, KeyError):
        return 2


if __name__ == "__main__":
    sys.exit(main())
