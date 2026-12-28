"""Authentication and report-redaction contracts (no network or Docker)."""

import importlib.util
import json
from pathlib import Path
import re
from urllib.error import HTTPError

import pytest


@pytest.fixture(autouse=True)
def scan_attribution_env(monkeypatch) -> None:
    monkeypatch.setenv("GITHUB_RUN_ID", "48169337873")


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/security/zap_access_scan.py"
SPEC = importlib.util.spec_from_file_location("zap_access_scan", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_auth_headers_are_exact_host_only() -> None:
    config = MODULE.auth_properties(("fake-id", "fake-secret"))
    assert config.count(".url=" + MODULE.HOST_PATTERN) == 2
    assert re.fullmatch(MODULE.HOST_PATTERN, "https://fastapi-sample.albandrieu.com/api")
    assert not re.fullmatch(MODULE.HOST_PATTERN, "https://fastapi-sample.albandrieu.com.evil.test/api")
    assert not re.fullmatch(MODULE.HOST_PATTERN, "https://evil.test/fastapi-sample.albandrieu.com/api")
    assert not re.fullmatch(MODULE.HOST_PATTERN, "http://fastapi-sample.albandrieu.com/api")


def test_report_drops_sensitive_requests_and_responses() -> None:
    payload = {
        "site": [
            {
                "@name": MODULE.ORIGIN,
                "alerts": [
                    {
                        "pluginid": "10021",
                        "riskcode": "1",
                        "confidence": "2",
                        "count": "1",
                        "name": "secret",
                        "instances": [{"uri": "https://example.test/?token=secret", "evidence": "secret"}],
                    },
                ],
            },
        ],
    }
    assert MODULE.alert_summary(payload) == [{"pluginId": 10021, "risk": 1, "confidence": 2, "instances": 1}]


def test_http_error_alert_keeps_only_status_codes() -> None:
    instances = [
        {"uri": "https://example.test/private", "evidence": "503"},
        {"uri": "https://example.test/private", "evidence": "503"},
        {"uri": "https://example.test/x", "evidence": "500"},
        {"uri": "https://example.test/x", "evidence": "secret 500"},
    ]
    alert = {"pluginid": "100000", "riskcode": "1", "confidence": "3", "count": "4", "instances": instances}
    summary = MODULE.alert_summary({"site": [{"@name": MODULE.ORIGIN, "alerts": [alert]}]})

    assert summary == [{"pluginId": 100000, "risk": 1, "confidence": 3, "instances": 4, "statuses": {"500": 1, "503": 2}}]


def test_blocking_alert_names_the_route_without_values_or_payload() -> None:
    secret = "private marker 0"  # noqa: S105 - canary, not a credential
    instances = [
        {"uri": f"{MODULE.ORIGIN}/v2/users/{secret}/edit?q={secret}", "method": "POST", "param": "user_name", "attack": f"{secret}' AND '1'='1", "evidence": secret},
        {"uri": f"{MODULE.ORIGIN}/api/items/10%20AND%201=1", "method": "GET", "param": "", "evidence": ""},
        {"uri": f"{MODULE.ORIGIN}/api", "method": f"X{secret}", "param": f"{secret}=1"},
    ]
    alert = {"pluginid": "40018", "riskcode": "3", "confidence": "2", "count": "3", "instances": instances}
    summary = MODULE.alert_summary({"site": [{"@name": MODULE.ORIGIN, "alerts": [alert]}]})

    assert summary[0]["locations"] == ["* /api param=*", "GET /api/items/* param=-", "POST /v2/users/*/edit param=user_name"]
    assert secret not in str(summary)


def test_only_blocking_alerts_publish_a_route() -> None:
    def alert(rule: str, risk: str) -> dict:
        return {"pluginid": rule, "riskcode": risk, "confidence": "2", "instances": [{"uri": f"{MODULE.ORIGIN}/api", "method": "GET"}]}

    blocking = MODULE.blocking_rules("api")
    payload = {"site": [{"@name": MODULE.ORIGIN, "alerts": [alert("10023", "1"), alert("10055", "2"), alert("90019", "3")]}]}
    rows = {row["pluginId"]: row for row in MODULE.alert_summary(payload, blocking)}

    assert blocking == {10021, 10023, 40018, 90020}
    assert rows[10023]["locations"] == rows[90019]["locations"] == ["GET /api param=-"]
    assert "locations" not in rows[10055]


def test_invalid_report_cannot_be_treated_as_clean() -> None:
    with pytest.raises(KeyError):
        MODULE.alert_summary({"invalid": []})


def test_empty_or_unrelated_site_cannot_be_reported_as_clean() -> None:
    for payload in ({"site": []}, {"site": [{"@name": "https://foreign.test", "alerts": []}]}):
        with pytest.raises(ValueError, match="expected target origin"):
            MODULE.alert_summary(payload)


def test_access_preflight_403_is_denied_without_leaking_headers(monkeypatch, capsys) -> None:
    class DenyingOpener:
        def open(self, request, timeout):
            assert request.full_url == MODULE.ORIGIN + "/"
            assert timeout == 15
            raise HTTPError(request.full_url, 403, "Forbidden", None, None)

    monkeypatch.setattr(MODULE, "build_opener", lambda *args: DenyingOpener())
    assert MODULE.preflight(("test-client-id", "test-client-secret")) == 1
    output = capsys.readouterr().out
    assert "DENIED (HTTP 403)" in output
    assert "Cloudflare Access service-token policy" in output
    assert "test-client-id" not in output
    assert "test-client-secret" not in output


def test_preflight_sends_an_explicit_user_agent(monkeypatch) -> None:
    # The default Python-urllib agent gets HTTP 403 from Cloudflare even with a valid Access token.
    seen = []

    class RecordingOpener:
        def open(self, request, timeout):
            seen.append(request.get_header("User-agent"))
            raise HTTPError(request.full_url, 403, "Forbidden", None, None)

    monkeypatch.setattr(MODULE, "build_opener", lambda *args: RecordingOpener())
    MODULE.preflight(("test-id", "test-secret"))
    assert seen and seen[0] and not seen[0].startswith("Python-urllib")


def test_http_500_preflight_is_not_mislabeled_as_access_denied(monkeypatch, capsys) -> None:
    class FailingOpener:
        def open(self, request, timeout):
            raise HTTPError(request.full_url, 500, "Internal Server Error", None, None)

    monkeypatch.setattr(MODULE, "build_opener", lambda *args: FailingOpener())
    assert MODULE.preflight(("test-id", "test-secret")) == 1
    output = capsys.readouterr().out
    assert "HTTP 500" in output
    assert "DENIED" not in output


def test_openapi_scan_is_bounded_by_zap_before_the_runner_timeout(monkeypatch, tmp_path, capsys) -> None:
    # Behind Access the active scan hit the 480 s subprocess timeout and left no report.
    (tmp_path / ".zap").mkdir()
    (tmp_path / ".zap" / "api-rules.tsv").write_text("", encoding="utf-8")
    monkeypatch.setattr(MODULE, "ROOT", tmp_path)
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        if command[:2] == ["docker", "run"]:
            raise MODULE.subprocess.TimeoutExpired(command, kwargs["timeout"])
        return MODULE.subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(MODULE.subprocess, "run", fake_run)
    assert MODULE.scan("openapi", ("test-id", "test-secret")) == 3
    zap_options = commands[0][commands[0].index("-z") + 1]
    assert f"scanner.maxScanDurationInMins={MODULE.ACTIVE_SCAN_MINUTES}" in zap_options
    assert MODULE.ACTIVE_SCAN_MINUTES * 60 < MODULE.SCAN_TIMEOUT_SECONDS
    assert "report=timeout" in capsys.readouterr().out


def test_scan_never_sends_a_common_password(monkeypatch, tmp_path) -> None:
    # A common password trips Cloudflare's limit: ZAP then takes the 429 for an SQL injection.
    (tmp_path / ".zap").mkdir()
    (tmp_path / ".zap" / "api-rules.tsv").write_text("", encoding="utf-8")
    monkeypatch.setattr(MODULE, "ROOT", tmp_path)
    configs = []

    def fake_run(command, **_kwargs):
        if command[:2] == ["docker", "run"]:
            mount = next(value for value in command if value.endswith(":/zap-auth.properties:ro"))
            configs.append(dict(line.split("=", 1) for line in Path(mount.split(":", 1)[0]).read_text(encoding="utf-8").splitlines()))
        return MODULE.subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(MODULE.subprocess, "run", fake_run)
    for _ in range(2):
        MODULE.scan("openapi", ("test-id", "test-secret"))

    prefix = "formhandler.fields.field(0)"
    assert all(config[f"{prefix}.fieldId"] == "password" and config[f"{prefix}.enabled"] == "true" for config in configs)
    values = [config[f"{prefix}.value"] for config in configs]
    assert values[0] != values[1] and min(map(len, values)) >= 32


def test_root_scan_writes_minimized_defectdojo_part(monkeypatch, tmp_path) -> None:
    (tmp_path / ".zap").mkdir()
    (tmp_path / ".zap" / "web-rules.tsv").write_text("", encoding="utf-8")
    monkeypatch.setattr(MODULE, "ROOT", tmp_path)
    alert = {"pluginid": "40012", "riskcode": "3", "confidence": "2", "instances": [{"uri": "https://fastapi-sample.albandrieu.com/?q=x", "evidence": "leak"}]}

    def fake_run(command, **kwargs):
        if command[:2] == ["docker", "run"]:
            work = Path(command[command.index("-v") + 1].split(":", 1)[0])
            (work / "report.json").write_text(json.dumps({"site": [{"@name": "https://fastapi-sample.albandrieu.com", "alerts": [alert]}]}), encoding="utf-8")
        return MODULE.subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(MODULE.subprocess, "run", fake_run)
    assert MODULE.scan("root", ("test-id", "test-secret")) == 0
    part = (tmp_path / "reports" / "dast" / "root.min.json").read_text(encoding="utf-8")
    assert json.loads(part) == {"site": [{"@name": "https://fastapi-sample.albandrieu.com", "alerts": [{"pluginid": "40012", "riskcode": "3", "alert": "ZAP passive rule 40012"}]}]}
    assert "uri" not in part and "leak" not in part


def test_true_nas_zap_attributes_only_same_host(monkeypatch) -> None:
    headers = MODULE.http_scan_headers("zap")
    data = MODULE.auth_properties(("fake-id", "fake-secret"), headers)
    assert data.count(".url=" + MODULE.HOST_PATTERN) == 4
    assert "fastapi-sample/zap/48169337873" in data
    assert "CF-Access-Client-Secret" in data
    assert "Nabla-Security-Scan/1.0" in data


def test_http_200_waf_challenge_is_not_a_healthy_preflight(monkeypatch, capsys) -> None:
    class ChallengeResponse:
        status = 200
        headers = {"cf-mitigated": "challenge"}

        def __enter__(self):
            return self

        def __exit__(self, _kind, _value, _tb):
            return False

        def read(self, _max_bytes):
            return b'class="op-eyebrow"'

    class ChallengeOpener:
        def open(self, request, timeout):
            assert request.full_url == MODULE.ORIGIN + "/"
            return ChallengeResponse()

    monkeypatch.setattr(MODULE, "build_opener", lambda *args: ChallengeOpener())
    assert MODULE.preflight(("test-id", "test-secret")) == 1
    output = capsys.readouterr().out
    assert "contract failed" in output
    assert "challenge" not in output
