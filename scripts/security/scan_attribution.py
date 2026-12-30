#!/usr/bin/env python3
"""Non-authenticating attribution and fail-closed HTTPS preflight for owned scans.

Compatible with nabla-compose's X-Nabla-Scan convention (PR #559).
Never treat a user-controlled header as authorization or as a WAF bypass.
SSH, TLS handshakes, SAST and SCA do not have meaningful HTTP headers.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping
import os
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

REPOSITORY = "fastapi-sample"
HTTP_TOOLS = frozenset({"zap", "nuclei", "httpx", "testssl", "head"})
NON_HTTP_TOOLS = frozenset(
    {
        "ssh-audit",
        "pqcscan-ssh",
        "pqcscan-tls",
        "nmap",
        "trivy",
        "semgrep",
        "betterleaks",
        "prowler",
        "codeql",
        "checkdmarc",
    },
)
RUN_ID_PATTERN = re.compile(r"(?:[0-9]{1,20}|manual-[A-Za-z0-9-]{1,32})\Z")
HTTP_STATUS_PATTERN = re.compile(r"HTTP/(?:1[.]0|1[.]1|2|3)(?:[.][0-9]+)?[ \t]+([0-9]{3})(?:[ \t]|$)", re.I)
MAX_HEADER_BYTES = 16_384
CLOUD_ORIGIN = "https://fastapi-sample.fastapicloud.dev/"
CLOUD_HOST_PATTERN = r"^https://fastapi-sample[.]fastapicloud[.]dev(?::443)?/.*$"


def scan_run_ref(tool: str, environ: Mapping[str, str] | None = None) -> str:
    """Trusted correlation syntax only, never a proof of scanner authenticity."""
    if tool not in HTTP_TOOLS | NON_HTTP_TOOLS:
        raise ValueError("unapproved scanner identifier")
    env = os.environ if environ is None else environ
    run = env.get("GITHUB_RUN_ID") or env.get("NABLA_SCAN_RUN_ID")
    if not isinstance(run, str) or not RUN_ID_PATTERN.fullmatch(run):
        raise ValueError("valid GITHUB_RUN_ID or NABLA_SCAN_RUN_ID required")
    return f"{REPOSITORY}/{tool}/{run}"


def http_scan_headers(tool: str, environ: Mapping[str, str] | None = None) -> dict[str, str]:
    if tool not in HTTP_TOOLS:
        raise ValueError("HTTP header attribution is not valid for this scanner")
    return {
        "User-Agent": f"Nabla-Security-Scan/1.0 ({REPOSITORY}; {tool})",
        "X-Nabla-Scan": scan_run_ref(tool, environ),
    }


def nuclei_header_args(environ: Mapping[str, str] | None = None) -> list[str]:
    headers = http_scan_headers("nuclei", environ)
    return [arg for name, value in headers.items() for arg in ("-H", f"{name}: {value}")]


def httpx_header_args(environ: Mapping[str, str] | None = None) -> list[str]:
    """Arguments for a separately approved httpx scan, not a new scan trigger."""
    headers = http_scan_headers("httpx", environ)
    return [arg for name, value in headers.items() for arg in ("-H", f"{name}: {value}")]


def testssl_header_args(environ: Mapping[str, str] | None = None) -> list[str]:
    """Labels optional HTTP tests; cannot label the TLS ClientHello."""
    headers = http_scan_headers("testssl", environ)
    return [
        "--user-agent",
        headers["User-Agent"],
        "--reqheader",
        "X-Nabla-Scan: " + headers["X-Nabla-Scan"],
    ]


def zap_replacer_properties(
    host_pattern: str,
    headers: Mapping[str, str],
    *,
    start_index: int = 0,
) -> str:
    """Host-constrained ZAP header replacement rules, without credentials."""
    if host_pattern not in {
        CLOUD_HOST_PATTERN,
        r"^https://fastapi-sample[.]albandrieu[.]com(?::443)?/.*$",
        r"^http://dast-target:8080/.*$",
    }:
        raise ValueError("unapproved host constraint")
    if set(headers) != {"User-Agent", "X-Nabla-Scan"}:
        raise ValueError("unexpected attribution headers")
    lines = []
    for index, (name, value) in enumerate(headers.items(), start_index):
        if not isinstance(value, str) or "\n" in value or "\r" in value:
            raise ValueError("invalid attribution value")
        prefix = f"replacer.full_list({index})"
        lines.extend(
            (
                f"{prefix}.description=nabla-scan-{index}",
                f"{prefix}.enabled=true",
                f"{prefix}.url={host_pattern}",
                f"{prefix}.matchtype=REQ_HEADER",
                f"{prefix}.matchstr={name}",
                f"{prefix}.regex=false",
                f"{prefix}.replacement={value}",
            ),
        )
    return "\n".join(lines) + "\n"


def verify_http_response(status: int, headers: Mapping[str, str]) -> None:
    """Any access challenge is an incomplete scan, even with HTTP 200."""
    if type(status) is not int or not 200 <= status < 300:
        raise ValueError("SCAN_PREFLIGHT_HTTP_BLOCKED")
    for name, value in headers.items():
        key = name.strip().lower()
        val = str(value).strip().lower()
        if key in {"x-vercel-mitigated", "cf-mitigated"} and val not in {"", "none"}:
            raise ValueError("SCAN_PREFLIGHT_WAF_BLOCKED")
        if key in {"retry-after", "www-authenticate", "proxy-authenticate"}:
            raise ValueError("SCAN_PREFLIGHT_ACCESS_BLOCKED")


def verify_header_file(code: str, path: Path) -> None:
    """Check curl's FINAL status block; do not emit response content."""
    if not re.fullmatch(r"[0-9]{3}", code):
        raise ValueError("SCAN_PREFLIGHT_INVALID_STATUS")
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_HEADER_BYTES:
        raise ValueError("SCAN_PREFLIGHT_INVALID_HEADERS")
    raw = path.read_text(encoding="utf-8")
    blocks = [part.strip() for part in raw.replace("\r\n", "\n").split("\n\n") if part.strip()]
    lines = blocks[-1].split("\n") if blocks else []
    match = HTTP_STATUS_PATTERN.match(lines[0]) if lines else None
    if not match or match[1] != code:
        raise ValueError("SCAN_PREFLIGHT_STATUS_MISMATCH")
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if not line or line.startswith((" ", "\t")) or ":" not in line:
            raise ValueError("SCAN_PREFLIGHT_INVALID_HEADERS")
        name, value = line.split(":", 1)
        if not re.fullmatch(r"[!#$%&'*+.^_\x60|~0-9A-Za-z-]+", name):
            raise ValueError("SCAN_PREFLIGHT_INVALID_HEADERS")
        lower = name.lower()
        # Duplicated mitigation headers must never hide a blocking value.
        if lower in fields and lower in {"x-vercel-mitigated", "cf-mitigated"}:
            raise ValueError("SCAN_PREFLIGHT_DUPLICATE_MITIGATION")
        fields[lower] = value.strip()
    verify_http_response(int(code), fields)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def preflight_public_origin(
    target: str,
    tool: str,
    environ: Mapping[str, str] | None = None,
) -> None:
    """Bounded single-origin request, without redirects or proxy credentials."""
    if target != CLOUD_ORIGIN or tool not in {"nuclei", "zap"}:
        raise ValueError("SCAN_PREFLIGHT_UNAPPROVED_TARGET")
    request = Request(CLOUD_ORIGIN, headers=http_scan_headers(tool, environ))
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=20) as response:
            verify_http_response(response.status, response.headers)
    except (HTTPError, URLError, OSError, TimeoutError):
        raise ValueError("SCAN_PREFLIGHT_UNREACHABLE_OR_BLOCKED") from None


def write_cloud_zap_config(environ: Mapping[str, str] | None = None) -> None:
    """Write a no-secret GitHub-run-local ZAP property file; fail on stale files."""
    path = Path(".zap/scan-attribution.properties")
    if path.exists() or path.is_symlink():
        raise ValueError("SCAN_ATTRIBUTION_OUTPUT_ALREADY_EXISTS")
    contents = zap_replacer_properties(CLOUD_HOST_PATTERN, http_scan_headers("zap", environ))
    with path.open("x", encoding="utf-8") as stream:
        # Only public run metadata, not tokens: ZAP's container user must read it.
        os.chmod(path, 0o644)
        stream.write(contents)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest="command", required=True)
    verify = command.add_parser("verify-response")
    verify.add_argument("http_code")
    verify.add_argument("header_file", type=Path)
    command.add_parser("cloud-zap-config")
    args = parser.parse_args()
    try:
        if args.command == "verify-response":
            verify_header_file(args.http_code, args.header_file)
            print("SCAN_PREFLIGHT_OK")
        else:
            write_cloud_zap_config()
            print("ZAP_SCAN_ATTRIBUTION_READY")
    except (ValueError, OSError, UnicodeError):
        print("SCAN_PREFLIGHT_BLOCKED: incomplete coverage; scanner NOT_RUN")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
