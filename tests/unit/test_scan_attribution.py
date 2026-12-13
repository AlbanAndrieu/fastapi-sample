"""Offline contracts for the shared, non-authenticating scan attribution."""

from __future__ import annotations

from pathlib import Path
import runpy
import tempfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
ATTR = runpy.run_path(str(ROOT / "scripts/security/scan_attribution.py"))
ENV = {"GITHUB_RUN_ID": "48169337873"}


def test_http_scanners_share_bababou_compose_marker_convention() -> None:
    for tool in ("zap", "nuclei", "httpx", "head", "testssl"):
        headers = ATTR["http_scan_headers"](tool, ENV)
        assert headers == {
            "User-Agent": f"Nabla-Security-Scan/1.0 (fastapi-sample; {tool})",
            "X-Nabla-Scan": f"fastapi-sample/{tool}/48169337873",
        }
    assert ATTR["nuclei_header_args"](ENV)[-1] == "X-Nabla-Scan: fastapi-sample/nuclei/48169337873"
    assert ATTR["httpx_header_args"](ENV)[-1] == "X-Nabla-Scan: fastapi-sample/httpx/48169337873"
    assert ATTR["testssl_header_args"](ENV)[-1] == "X-Nabla-Scan: fastapi-sample/testssl/48169337873"


@pytest.mark.parametrize("run", ["", "../admin", "123\r\nInjected: yes", " run", "1" * 100])
def test_untracked_or_injected_run_is_rejected(run: str) -> None:
    with pytest.raises(ValueError):
        ATTR["http_scan_headers"]("nuclei", {"GITHUB_RUN_ID": run})


def test_non_http_scanners_cannot_inject_http_headers() -> None:
    for tool in (
        "ssh-audit",
        "pqcscan-ssh",
        "pqcscan-tls",
        "trivy",
        "semgrep",
        "betterleaks",
        "prowler",
        "codeql",
        "checkdmarc",
    ):
        assert ATTR["scan_run_ref"](tool, ENV) == f"fastapi-sample/{tool}/48169337873"
        with pytest.raises(ValueError):
            ATTR["http_scan_headers"](tool, ENV)
    assert ATTR["scan_run_ref"]("ssh-audit", {"NABLA_SCAN_RUN_ID": "manual-CHG123"}) == "fastapi-sample/ssh-audit/manual-CHG123"


def test_host_scoped_zap_rules_are_non_secret() -> None:
    pattern = ATTR["CLOUD_HOST_PATTERN"]
    data = ATTR["zap_replacer_properties"](pattern, ATTR["http_scan_headers"]("zap", ENV))
    assert data.count(".url=" + pattern) == 2
    assert "X-Nabla-Scan" in data and "User-Agent" in data
    assert "fastapi-sample/zap/48169337873" in data
    assert "CF-Access-" not in data
    with pytest.raises(ValueError):
        ATTR["zap_replacer_properties"](".*", ATTR["http_scan_headers"]("zap", ENV))


def test_final_http_block_and_mitigation_are_enforced_without_echo() -> None:
    verify = ATTR["verify_header_file"]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "headers"
        path.write_text("HTTP/1.1 200 Connection established\r\n\r\nHTTP/2 200\r\ncontent-type: text/html\r\n\r\n")
        verify("200", path)
        path.write_text("HTTP/1.1 200 OK\r\ncontent-type: text/html\r\n\r\n")
        verify("200", path)
        for code, raw in (
            ("200", "HTTP/2 429\r\nretry-after: 60\r\n\r\n"),
            ("429", "HTTP/2 429\r\n\r\n"),
            ("200", "HTTP/2 200\r\ncf-mitigated: challenge\r\n\r\n"),
            ("200", "HTTP/2 200\r\nx-vercel-mitigated: deny\r\n\r\n"),
            ("200", "HTTP/2 200\r\nwww-authenticate: Basic\r\n\r\n"),
            ("200", "HTTP/2 200\r\nretry-after: 4\r\n\r\n"),
            ("200", "HTTP/2 200\r\nx-vercel-mitigated: none\r\nx-vercel-mitigated: challenge\r\n\r\n"),
            ("200", "HTTP/2 200\r\n injected: header\r\n\r\n"),
        ):
            path.write_text(raw)
            with pytest.raises(ValueError, match="SCAN_PREFLIGHT_"):
                verify(code, path)
        path.write_text("X" * 20_000)
        with pytest.raises(ValueError):
            verify("200", path)


def test_owned_preflight_rejects_foreign_origin_without_network() -> None:
    for target in (
        "https://evil.example/",
        "http://fastapi-sample.fastapicloud.dev/",
        "https://fastapi-sample.fastapicloud.dev.evil/",
    ):
        with pytest.raises(ValueError, match="UNAPPROVED_TARGET"):
            ATTR["preflight_public_origin"](target, "nuclei", ENV)


def test_cloud_zap_file_fails_closed_on_existing_output(monkeypatch, tmp_path: Path) -> None:
    (tmp_path / ".zap").mkdir()
    monkeypatch.chdir(tmp_path)
    write = ATTR["write_cloud_zap_config"]
    write(ENV)
    config = tmp_path / ".zap/scan-attribution.properties"
    assert config.stat().st_mode & 0o022 == 0  # no group/world write; container-readable
    assert "fastapi-sample/zap/48169337873" in config.read_text()
    with pytest.raises(ValueError, match="OUTPUT_ALREADY_EXISTS"):
        write(ENV)


def test_integrated_zap_nuclei_workflows_keep_scope_and_policy() -> None:
    workflow = (ROOT / ".github/workflows/security-zap.yml").read_text(encoding="utf-8")
    local = (ROOT / "scripts/security/run_security_scans.py").read_text(encoding="utf-8")
    truenas = (ROOT / "scripts/security/zap_access_scan.py").read_text(encoding="utf-8")
    assert "cloud-zap-config" in workflow
    assert workflow.count('scan-contract.py" http-preflight "$status" "$headers" --mode 2xx') == 2
    assert "scan_attribution.py verify-response" not in workflow
    assert "zap_access_scan.py preflight" in workflow
    assert workflow.count("-configfile /zap/wrk/.zap/scan-attribution.properties") == 2
    assert "X-Nabla-Scan: fastapi-sample/zap/${GITHUB_RUN_ID}" in workflow
    assert "github.ref == 'refs/heads/master'" in workflow
    assert "preflight_public_origin(target, tool)" in local
    assert "*nuclei_header_args()" in local
    assert "-configfile /zap-scan-attribution.properties" in local
    assert "zap_replacer_properties(HOST_PATTERN, attribution" in truenas
    assert "CF_ACCESS_CLIENT_SECRET" in workflow
    assert "fail_action: true" in workflow
    assert "continue-on-error: true" in workflow
