"""Bounded authenticated ZAP runner; publish only credential-free alert IDs."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

try:
    from dast_profiles import INTERNAL_ORIGIN, TRUENAS_ORIGIN, plan, select_scope
    from dast_internal import DOCKER_ID, new_report_dir, preflight_internal, require_manual, verify_network
    from scan_attribution import http_scan_headers, verify_http_response, zap_replacer_properties
    from zap_minimize import dump as dump_minimized
    from zap_minimize import MAX_RAW_BYTES, minimize, read
    from zap_receipts import bind_part, scoped_report
except ModuleNotFoundError:  # imported with importlib by offline tests
    from scripts.security.dast_profiles import INTERNAL_ORIGIN, TRUENAS_ORIGIN, plan, select_scope
    from scripts.security.dast_internal import DOCKER_ID, new_report_dir, preflight_internal, require_manual, verify_network
    from scripts.security.scan_attribution import http_scan_headers, verify_http_response, zap_replacer_properties
    from scripts.security.zap_minimize import dump as dump_minimized
    from scripts.security.zap_minimize import MAX_RAW_BYTES, minimize, read
    from scripts.security.zap_receipts import bind_part, scoped_report

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = TRUENAS_ORIGIN
HOST_PATTERN = r"^https://fastapi-sample[.]albandrieu[.]com(?::443)?/.*$"
IMAGE = "ghcr.io/zaproxy/zaproxy:2.17.0"
SCAN_TIMEOUT_SECONDS = 480
ACTIVE_SCAN_MINUTES = 5  # leaves ZAP start-up and report writing inside SCAN_TIMEOUT_SECONDS
TARGETS = {
    "root": ("/", "web", b'class="op-eyebrow"'),
    "api": ("/api", "web", b'id="health-board"'),
    "openapi": ("/openapi.json", "api", None),
}
HTTP_ERROR_RULE = 100000  # "A Server/Client Error response code was returned"
HIGH_RISK = 3
MAX_LOCATIONS = 10
# Literal route segments and declared parameter names only: identifiers, payloads and tokens become "*".
ROUTE_SEGMENT = re.compile(r"v[0-9]|[a-z][a-z_.-]{0,31}")
PARAMETER_NAME = re.compile(r"[A-Za-z][A-Za-z_-]{0,31}")
HTTP_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
KEYS = ("CF_ACCESS_CLIENT_ID", "CF_ACCESS_CLIENT_SECRET")
HEADERS = ("CF-Access-Client-Id", "CF-Access-Client-Secret")
# Cloudflare may deny Python-urllib; both preflight and ZAP use the shared scan agent.


class NoRedirect(HTTPRedirectHandler):
    """Credentials are never forwarded across an HTTP redirect."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def credentials() -> tuple[str, str]:
    values = tuple(os.environ.get(key, "") for key in KEYS)
    if not all(re.fullmatch(r"[A-Za-z0-9_.-]+", value) for value in values):
        raise ValueError("Access service token missing or malformed")
    return values[0], values[1]


def auth_properties(values: tuple[str, str], attribution: dict[str, str] | None = None) -> str:
    """Both headers are scoped to exactly one HTTPS host."""
    lines = []
    for index, (header, value) in enumerate(zip(HEADERS, values, strict=True)):
        prefix = f"replacer.full_list({index})"
        lines.extend(
            [
                f"{prefix}.description=cloudflare-access-{index}",
                f"{prefix}.enabled=true",
                f"{prefix}.url={HOST_PATTERN}",
                f"{prefix}.matchtype=REQ_HEADER",
                f"{prefix}.matchstr={header}",
                f"{prefix}.regex=false",
                f"{prefix}.replacement={value}",
            ],
        )
    if attribution is not None:
        lines.extend(zap_replacer_properties(HOST_PATTERN, attribution, start_index=len(HEADERS)).splitlines())
    return "\n".join(lines) + "\n"


def form_properties() -> str:
    """Fill password fields with a fresh random value instead of ZAP's default "ZAP".

    A reproduced 401/429 mix triggered SQL injection rule 40018 on /auth/jwt/login.
    The leaked-password rule is a suspected production cause, not a confirmed event.
    """
    prefix = "formhandler.fields.field(0)"
    return f"{prefix}.fieldId=password\n{prefix}.value={secrets.token_urlsafe(24)}\n{prefix}.enabled=true\n"


def preflight(values: tuple[str, str]) -> int:
    attribution = http_scan_headers("zap")
    opener = build_opener(ProxyHandler({}), NoRedirect())
    for path, _, marker in TARGETS.values():
        try:
            request = Request(ORIGIN + path, headers={**dict(zip(HEADERS, values, strict=True)), **attribution})  # noqa: S310 - pinned HTTPS origin
            with opener.open(request, timeout=15) as response:
                verify_http_response(response.status, response.headers)
                if response.status != 200:
                    raise ValueError("unexpected HTTP status")
                data = response.read(2_000_001)
            if len(data) > 2_000_000:
                raise ValueError("response exceeds budget")
            if marker is not None:
                if marker not in data:
                    raise ValueError("HTML route marker missing")
            else:
                spec = json.loads(data)
                if not isinstance(spec.get("openapi"), str) or not isinstance(spec.get("paths"), dict):
                    raise ValueError("OpenAPI contract missing")
        except HTTPError as exc:
            # Authentication denials are not proof that the service is DOWN
            # or that an active scan ran. Preserve the blocking CI result.
            if exc.code in (401, 403):
                print(
                    f"DAST preflight {path}: DENIED (HTTP {exc.code}); verify Cloudflare Access service-token policy and dast-truenas environment",
                )
            else:
                print(f"DAST preflight {path}: HTTP {exc.code}")
            return 1
        except (URLError, TimeoutError, OSError, ValueError, TypeError, AttributeError):
            print(f"DAST preflight {path}: transport or application contract failed")
            return 1
        print(f"DAST preflight {path}: HTTP 200, application marker verified")
    return 0


def error_statuses(alert: dict) -> dict[str, int]:
    """Count HTTP codes: a fail-closed 503 and a crash 500 need different triage."""
    codes = Counter(str(instance.get("evidence", "")) for instance in alert.get("instances", []))
    return {code: count for code, count in sorted(codes.items()) if re.fullmatch(r"[45][0-9]{2}", code)}


def blocking_rules(kind: str) -> frozenset[int]:
    """Rules that fail the job, read from the policy given to ZAP."""
    rows = (line.split("\t") for line in (ROOT / ".zap" / f"{kind}-rules.tsv").read_text(encoding="utf-8").splitlines())
    return frozenset(int(row[0]) for row in rows if len(row) > 1 and row[0].isdigit() and row[1] == "FAIL")


def alert_locations(alert: dict) -> list[str]:
    """Name the route and parameter of a blocking alert; never a value, query, payload or evidence."""
    found = set()
    for instance in alert.get("instances", []):
        method = str(instance.get("method", ""))
        segments = urlsplit(str(instance.get("uri", ""))).path.split("/")[1:]
        route = "/" + "/".join(part if not part or ROUTE_SEGMENT.fullmatch(part) else "*" for part in segments)
        parameter = str(instance.get("param", ""))
        name = parameter if PARAMETER_NAME.fullmatch(parameter) else "*" if parameter else "-"
        found.add(f"{method if method in HTTP_METHODS else '*'} {route} param={name}")
    return sorted(found)[:MAX_LOCATIONS]


def alert_summary(payload: dict, blocking: frozenset[int] = frozenset(), *, origin: str = ORIGIN) -> list[dict]:
    """Allowlist scanner metadata: numbers, plus the route of alerts that block; no evidence or raw headers."""
    rows = []
    allowed = {origin, origin + "/"}
    if origin == ORIGIN:
        allowed.update({origin + ":443", origin + ":443/"})
    expected_sites = [site for site in payload["site"] if site.get("@name") in allowed]
    if not expected_sites or (origin == INTERNAL_ORIGIN and len(expected_sites) != len(payload["site"])):
        raise ValueError("no report for the expected target origin")
    for site in expected_sites:
        for alert in site["alerts"]:
            row = {
                "pluginId": int(alert["pluginid"]),
                "risk": int(alert["riskcode"]),
                "confidence": int(alert["confidence"]),
                "instances": int(alert.get("count", len(alert.get("instances", [])))),
            }
            if not (row["pluginId"] > 0 and 0 <= row["risk"] <= 3 and 0 <= row["confidence"] <= 4 and row["instances"] >= 0):
                raise ValueError("invalid alert metadata")
            if row["pluginId"] == HTTP_ERROR_RULE:
                row["statuses"] = error_statuses(alert)
            if row["risk"] == HIGH_RISK or row["pluginId"] in blocking:
                row["locations"] = alert_locations(alert)
            rows.append(row)
    return rows


def _scan_context(values: tuple[str, str] | None, internal_network: str | None, private_dir: Path | None) -> tuple[str, Path, str]:
    attribution = http_scan_headers("zap")
    if internal_network is None:
        if values is None or private_dir is not None:
            raise ValueError("external scan requires Access token and standard output")
        return ORIGIN, ROOT / "reports" / "dast", auth_properties(values, attribution)
    if values is not None or private_dir is None or not DOCKER_ID.fullmatch(internal_network):
        raise ValueError("internal scan requires inspected network, private output and no Access token")
    return INTERNAL_ORIGIN, private_dir, zap_replacer_properties(r"^http://dast-target:8080/.*$", attribution)


def _classify_report(payload: dict, result: dict, kind: str, origin: str) -> None:
    result["alerts"] = alert_summary(payload, blocking_rules(kind), origin=origin)
    if any(row.get("statuses", {}).get("429", 0) for row in result["alerts"]):
        result["coverageState"] = "rate_limited"
    elif result["scanExitCode"] not in (0, 1, 2):
        result["coverageState"] = "incomplete"
    else:
        result["coverageState"] = "report_received"


def scan(target: str, values: tuple[str, str] | None, *, internal_network: str | None = None, private_dir: Path | None = None) -> int:
    path, kind, _ = TARGETS[target]
    internal = internal_network is not None
    origin, report_dir, properties = _scan_context(values, internal_network, private_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    profile = plan("zap", "internal" if internal else "external", "fixture" if internal else "truenas")
    profile.pop("state")
    result = {
        "target": target,
        "scanExitCode": 3,
        "reportState": "unavailable",
        "coverageState": "unknown",
        "dastProfile": profile,
        "alerts": [],
    }
    with tempfile.TemporaryDirectory(prefix="nabla-zap-") as directory:
        root = Path(directory)
        work = root / "work"
        work.mkdir()
        work.chmod(0o777)  # Bind-mounted writable directory on an ephemeral runner.
        config = root / "auth.properties"
        config.write_text(properties + form_properties(), encoding="utf-8")
        config.chmod(0o444)  # Enclosing directory remains private; Docker mount is read-only.
        shutil.copyfile(ROOT / ".zap" / f"{kind}-rules.tsv", work / "rules.tsv")
        name = root.name
        command = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--network",
            internal_network or "bridge",
            *(["--pull=never"] if internal else []),
            "-v",
            f"{work}:/zap/wrk:rw",
            "-v",
            f"{config}:/zap-auth.properties:ro",
            IMAGE,
            "zap-baseline.py" if kind == "web" else "zap-api-scan.py",
            "-t",
            origin + path,
            "-c",
            "rules.tsv",
            "-J",
            "report.json",
            "-I",
            "-T",
            "4",
            "-s",
            "-z",
            "-configfile /zap-auth.properties"
            # Behind Cloudflare Access the active scan outlasted the 480 s budget below and
            # left no report; ZAP stops itself first and still writes report.json.
            + (f" -config scanner.maxScanDurationInMins={ACTIVE_SCAN_MINUTES}" if kind == "api" else ""),
        ]
        if kind == "api":
            command.extend(["-f", "openapi"])
        # Raw scanner output can contain credentials or application responses.
        # Never stream it to GitHub logs or upload its raw reports.
        try:
            completed = subprocess.run(
                command,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=SCAN_TIMEOUT_SECONDS,
            )
            result["scanExitCode"] = completed.returncode
            raw = work / "report.json"
            payload = read(raw, MAX_RAW_BYTES)
            payload = payload if internal else scoped_report(payload, "truenas")
            _classify_report(payload, result, kind, origin)
            # Never mix the synthetic internal receipt into the external DefectDojo import.
            if not internal:
                part = report_dir / f"{target}.min.json"
                dump_minimized(minimize(payload), part)
                bind_part(result, part)
            result["reportState"] = "sanitized"

        except subprocess.TimeoutExpired:
            result["reportState"] = "timeout"
        except (OSError, ValueError, KeyError, TypeError):
            result["reportState"] = "unavailable"
        finally:
            try:
                subprocess.run(
                    ["docker", "rm", "-f", name],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                )
            except (OSError, subprocess.TimeoutExpired):
                result["reportState"] = "unavailable"
    (report_dir / f"{target}.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"DAST {target}: exit={result['scanExitCode']} report={result['reportState']} coverage={result['coverageState']} alerts={len(result['alerts'])}")
    for row in result["alerts"]:
        for location in row.get("locations", ()):
            print(f"DAST {target}: rule {row['pluginId']} risk={row['risk']} confidence={row['confidence']} at {location}")
    if result["reportState"] != "sanitized" or result["coverageState"] in ("rate_limited", "incomplete"):
        return 3
    return int(result["scanExitCode"])


def run_internal(args: argparse.Namespace) -> int:
    """Manual isolated fixture only; no fallback to a public or LAN origin."""
    try:
        require_manual(os.environ, args.confirm_isolated_fixture)
        select_scope("zap", "internal", "fixture")
        if args.target != "preflight" and args.output_dir is None:
            raise ValueError("private output directory required")
        if args.target == "preflight" and args.output_dir is not None:
            raise ValueError("preflight does not create reports")
        attribution = http_scan_headers("zap")
        identity = verify_network()
        network_id = identity[0]
        paths = [(path, marker.decode("ascii") if marker else None) for name, (path, _, marker) in TARGETS.items() if args.target in ("preflight", name)]
        preflight_internal(IMAGE, network_id, paths, attribution)
        if args.target == "preflight":
            print("DAST internal fixture preflight: verified")
            return 0
        directory = new_report_dir(args.output_dir, ROOT)
        # Re-inspect after preflight; a changed network or member is not the approved scope.
        if verify_network() != identity:
            raise ValueError("isolated network changed")
        previous_umask = os.umask(0o077)
        try:
            return scan(args.target, None, internal_network=network_id, private_dir=directory)
        finally:
            os.umask(previous_umask)
    except (OSError, ValueError):
        print("DAST internal fixture refused; NOT_RUN")
        return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("preflight", *TARGETS))
    parser.add_argument("--profile", choices=("external", "internal"), default="external")
    parser.add_argument("--confirm-isolated-fixture", action="store_true")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    if args.profile == "internal":
        return run_internal(args)
    if args.confirm_isolated_fixture or args.output_dir is not None:
        parser.error("internal options require --profile internal")
    try:
        values = credentials()
    except ValueError:
        print("DAST Access credentials missing or malformed")
        return 2
    try:
        return preflight(values) if args.target == "preflight" else scan(args.target, values)
    except ValueError:
        print("DAST scan attribution unavailable; NOT_RUN")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
