"""Contrat du rapport ZAP minimisé importé par le collecteur DefectDojo (nabla-compose)."""

import json
from pathlib import Path

import pytest
import yaml

from scripts.security import zap_minimize

ROOT = Path(__file__).resolve().parents[2]
TRUENAS = "https://fastapi-sample.albandrieu.com"
CLOUD = "https://fastapi-sample.fastapicloud.dev"


def raw_alert(plugin: str, risk: str) -> dict:
    return {
        "pluginid": plugin,
        "riskcode": risk,
        "confidence": "2",
        "alert": "Raw scanner label",
        "desc": "<p>raw</p>",
        "instances": [{"uri": TRUENAS + "/api?token=leak", "evidence": "Set-Cookie: session=abc", "param": "x"}],
    }


def test_minimize_keeps_only_high_rule_ids_per_target_origin() -> None:
    raw = {
        "@version": "2.17.0",
        "site": [
            {"@name": TRUENAS, "@host": "fastapi-sample.albandrieu.com", "alerts": [raw_alert("40012", "3"), raw_alert("10038", "2"), raw_alert("40012", "3")]},
            {"@name": "https://fonts.example.net", "alerts": [raw_alert("90001", "3")]},
        ],
    }
    assert zap_minimize.minimize(raw) == {
        "site": [{"@name": TRUENAS, "alerts": [{"pluginid": "40012", "riskcode": "3", "alert": "ZAP passive rule 40012"}]}],
    }


@pytest.mark.parametrize("port", ["", ":80", ":80/"])
def test_plain_http_findings_join_the_https_origin(port: str) -> None:
    """ZAP's active scan also visits http://: neither fail the report nor lose a HIGH."""
    http = CLOUD.replace("https", "http") + port
    raw = {"site": [{"@name": http, "alerts": [raw_alert("40018", "3"), raw_alert("100001", "1")]}, {"@name": CLOUD, "alerts": [raw_alert("40012", "3")]}]}
    (site,) = zap_minimize.minimize(raw)["site"]
    assert site["@name"] == CLOUD
    assert [alert["pluginid"] for alert in site["alerts"]] == ["40018", "40012"]


@pytest.mark.parametrize("suffix", [":8080", "/admin", "?x=1"])
def test_unexpected_http_origin_is_still_refused(suffix: str) -> None:
    raw = {"site": [{"@name": CLOUD.replace("https", "http") + suffix, "alerts": []}]}
    with pytest.raises(ValueError, match="outside allowlist"):
        zap_minimize.minimize(raw)


def test_merge_aggregates_truenas_and_cloud_parts(tmp_path: Path) -> None:
    parts = []
    for name, origin, plugin in (("t.min.json", TRUENAS + ":443", "40012"), ("c.min.json", CLOUD, "40018")):
        part = tmp_path / name
        zap_minimize.dump(zap_minimize.minimize({"site": [{"@name": origin, "alerts": [raw_alert(plugin, "3")]}]}), part)
        parts.append(part)
    out = tmp_path / "out" / "report_json.json"
    assert zap_minimize.main(["merge", str(out), *map(str, parts)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    zap_minimize.validate_minimized(report)
    assert [site["@name"] for site in report["site"]] == [TRUENAS, CLOUD]
    text = out.read_text(encoding="utf-8")
    for leak in ("uri", "evidence", "Cookie", "token", "instances", "/api"):
        assert leak not in text


@pytest.mark.parametrize(
    "report",
    [
        {"site": [{"@name": TRUENAS, "alerts": [{"pluginid": "40012", "riskcode": "3", "alert": "ZAP passive rule 40012", "uri": TRUENAS + "/api"}]}]},
        {"site": [{"@name": TRUENAS, "alerts": [{"pluginid": "40012", "riskcode": "3", "alert": "Set-Cookie: session=abc"}]}]},
        {"site": [{"@name": TRUENAS + "/api", "alerts": []}]},
        {"site": [{"@name": "https://evil.example", "alerts": []}]},
        {"site": [{"@name": TRUENAS, "alerts": []}], "@version": "2.17.0"},
    ],
)
def test_validate_rejects_url_evidence_or_foreign_origin(report: dict) -> None:
    with pytest.raises(ValueError):
        zap_minimize.validate_minimized(report)


def test_merge_writes_nothing_when_a_part_leaks(tmp_path: Path) -> None:
    leaky = tmp_path / "leak.min.json"
    leaky.write_text(
        json.dumps({"site": [{"@name": CLOUD, "alerts": [{"pluginid": "1", "riskcode": "3", "alert": "ZAP passive rule 1", "evidence": "secret"}]}]}),
        encoding="utf-8",
    )
    out = tmp_path / "report_json.json"
    assert zap_minimize.main(["merge", str(out), str(leaky)]) == 1
    assert not out.exists()


def test_scan_cadence_matches_defectdojo_contract() -> None:
    zap = yaml.safe_load((ROOT / ".github/workflows/security-zap.yml").read_text(encoding="utf-8"))
    assert zap[True]["schedule"] == [{"cron": "0 4 * * 1"}]
    final = zap["jobs"]["defectdojo_report"]
    assert final["needs"] == ["dast_truenas", "dast_cloud"]
    upload = final["steps"][-1]
    assert upload["with"]["name"] == "zap-fastapi-report-${{ github.run_id }}"
    assert upload["with"]["path"] == "zap-defectdojo/report_json.json"
    assert upload["with"]["retention-days"] == 7

    docker_text = (ROOT / ".github/workflows/docker-build.yml").read_text(encoding="utf-8")
    docker = yaml.safe_load(docker_text)
    assert docker[True]["schedule"] == [{"cron": "0 3 * * *"}, {"cron": "0 6 * * 3"}]
    steps = docker["jobs"]["build-template"]["steps"]
    for step in steps:
        if "push" in step.get("name", "").lower() or "login" in step.get("name", "").lower():
            assert "github.event.schedule == '0 6 * * 3'" in step["if"]
    trivy = next(step for step in steps if step.get("name") == "Publish native Trivy report for LAN collector")
    assert trivy["with"]["name"] == "defectdojo-fastapi-trivy-${{ github.sha }}"
    assert trivy["with"]["retention-days"] == 3
    assert "github.event.schedule" not in trivy["if"]
