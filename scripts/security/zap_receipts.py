"""Bind external ZAP parts to their scope, CI run and observed coverage.

Only the existing minimized report format is sent to the LAN collector.
A receipt is observation metadata, never authorization to close findings.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

try:
    from dast_profiles import plan, select_scope
    from zap_minimize import HOSTS, MAX_RAW_BYTES, MAX_SAFE_BYTES, decode, dump, https_origin, merge, minimize, read, validate_minimized
except ModuleNotFoundError:
    from scripts.security.dast_profiles import plan, select_scope
    from scripts.security.zap_minimize import HOSTS, MAX_RAW_BYTES, MAX_SAFE_BYTES, decode, dump, https_origin, merge, minimize, read, validate_minimized

SURFACES = {"root": "truenas", "api": "truenas", "openapi": "truenas", "cloud-web": "cloud", "cloud-api": "cloud"}
HTTP_ERROR_RULE = "100000"


def run_identity(environ: Mapping[str, str] | None = None) -> dict | None:
    env = os.environ if environ is None else environ
    revision = env.get("GITHUB_SHA", "")
    run = env.get("GITHUB_RUN_ID", "")
    attempt = env.get("GITHUB_RUN_ATTEMPT", "")
    if re.fullmatch(r"[a-f0-9]{40}", revision) and re.fullmatch(r"[1-9][0-9]{0,19}", run) and re.fullmatch(r"[1-9][0-9]{0,8}", attempt):
        return {"sha": revision, "runId": run, "attempt": attempt}
    return None


def profile_metadata(target: str) -> dict:
    metadata = plan("zap", "external", target)
    metadata.pop("state")
    return metadata


def scoped_report(raw: dict, target: str) -> dict:
    """Keep HTTP/HTTPS aliases of the expected origin; reject cross-target evidence."""
    origin = select_scope("zap", "external", target).origin
    sites = raw.get("site")
    if not isinstance(sites, list):
        raise ValueError("invalid ZAP site set")
    kept = []
    for site in sites:
        if not isinstance(site, dict) or not isinstance(site.get("@name"), str):
            raise ValueError("invalid ZAP site")
        if urlsplit(site["@name"]).hostname not in HOSTS:
            continue
        canonical = https_origin(site)
        if canonical["@name"] not in {origin, origin + "/", origin + ":443", origin + ":443/"}:
            raise ValueError("ZAP report outside target scope")
        kept.append(canonical)
    if not kept:
        raise ValueError("missing expected ZAP site")
    return {"site": kept}


def observed_rate_limit(raw: dict) -> bool:
    """Look only at exact HTTP status evidence for ZAP's HTTP error rule."""
    for site in raw["site"]:
        for alert in site["alerts"]:
            if str(alert.get("pluginid")) == HTTP_ERROR_RULE:
                instances = alert.get("instances", [])
                if not isinstance(instances, list) or not all(isinstance(item, dict) for item in instances):
                    raise ValueError("invalid HTTP error instances")
                if any(str(item.get("evidence")) == "429" for item in instances):
                    return True
    return False


def bind_part(receipt: dict, path: Path) -> None:
    receipt["reportSha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    receipt["runIdentity"] = run_identity()
    receipt["closureAuthorized"] = False


def cloud_part(raw_path: Path, folder: Path, surface: str, outcome: str) -> int:
    if SURFACES.get(surface) != "cloud" or outcome not in ("success", "failure", "cancelled"):
        raise ValueError("invalid Cloud scan scope or outcome")
    receipt = {
        "target": surface,
        "dastProfile": profile_metadata("cloud"),
        "scanOutcome": outcome,
        "reportState": "unavailable",
        "coverageState": "unknown",
        "runIdentity": run_identity(),
        "closureAuthorized": False,
    }
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / f"{surface}.min.json"
    try:
        if part.exists() or part.is_symlink() or (folder / f"{surface}.json").exists():
            raise ValueError("stale ZAP output")
        scoped = scoped_report(read(raw_path, MAX_RAW_BYTES), "cloud")
        minimized = minimize(scoped)
        rate_limited = observed_rate_limit(scoped)
        dump(minimized, part)
        bind_part(receipt, part)
        receipt["reportState"] = "sanitized"
        receipt["coverageState"] = "rate_limited" if rate_limited else ("report_received" if outcome == "success" else "incomplete")
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print("Cloud ZAP report unavailable; no import authorization")
    (folder / f"{surface}.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"Cloud ZAP {surface}: coverage={receipt['coverageState']}")
    return 0 if receipt["coverageState"] == "report_received" and receipt["runIdentity"] is not None else 3


def verified_part(folder: Path, surface: str, identity: dict) -> dict:
    """Require one canonical part for exactly one expected surface and current run."""
    target = SURFACES[surface]
    receipt = read(folder / f"{surface}.json", MAX_SAFE_BYTES)
    if (
        receipt.get("target") != surface
        or receipt.get("dastProfile") != profile_metadata(target)
        or receipt.get("runIdentity") != identity
        or receipt.get("reportState") != "sanitized"
        or receipt.get("coverageState") != "report_received"
        or receipt.get("closureAuthorized") is not False
    ):
        raise ValueError("missing or incomplete external ZAP receipt")
    _require_success(receipt, target)
    part = folder / f"{surface}.min.json"
    if part.is_symlink() or part.stat().st_size > MAX_SAFE_BYTES:
        raise ValueError("invalid minimized ZAP part")
    contents = part.read_bytes()
    if len(contents) > MAX_SAFE_BYTES or receipt.get("reportSha256") != hashlib.sha256(contents).hexdigest():
        raise ValueError("ZAP part digest mismatch")
    report = decode(contents)
    validate_minimized(report)
    origin = select_scope("zap", "external", target).origin
    if [site["@name"] for site in report["site"]] != [origin]:
        raise ValueError("ZAP part origin mismatch")
    return report


def _require_success(receipt: dict, target: str) -> None:
    if target == "cloud":
        if receipt.get("scanOutcome") != "success":
            raise ValueError("Cloud policy did not pass")
    elif type(receipt.get("scanExitCode")) is not int or receipt["scanExitCode"] != 0:
        raise ValueError("TrueNAS policy did not pass")


def verified_merge(folder: Path, out: Path) -> None:
    """All five expected surfaces must be present; no partial collector report."""
    identity = run_identity()
    if identity is None or out.exists() or out.is_symlink():
        raise ValueError("missing CI identity or stale collector report")
    if {p.name for p in folder.glob("*.min.json")} != {f"{surface}.min.json" for surface in SURFACES}:
        raise ValueError("incomplete or unexpected ZAP parts")
    parts = [verified_part(folder, surface, identity) for surface in SURFACES]
    dump(merge(parts), out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    cloud = sub.add_parser("cloud-part")
    cloud.add_argument("raw", type=Path)
    cloud.add_argument("folder", type=Path)
    cloud.add_argument("surface", choices=("cloud-web", "cloud-api"))
    cloud.add_argument("outcome", choices=("success", "failure", "cancelled"))
    combined = sub.add_parser("merge-verified")
    combined.add_argument("folder", type=Path)
    combined.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "cloud-part":
            return cloud_part(args.raw, args.folder, args.surface, args.outcome)
        verified_merge(args.folder, args.out)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print("External ZAP coverage or evidence incomplete; no collector report published")
        return 3
    print("All expected external ZAP surface receipts verified; closure not authorized")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
