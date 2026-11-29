"""Display aliases and retired status without changing service or probe identity."""

from __future__ import annotations

import pytest

from nabla.api.catalog_routes import routes_from_catalog, sickz_targets
from nabla.api.sickz_checks import _RowMaps, _internal_skip_checks, _probe_alias_group
from nabla.api.sickz_row_metadata import row_ui_metadata


@pytest.mark.parametrize(
    ("hostname", "label"),
    [
        ("login.albandrieu.com", "Login Honeypot (Project Honey Pot)"),
        ("immich.albandrieu.com", "Immich"),
        ("reactive.albandrieu.com", "Reactive Resume"),
        ("netbootxyz.albandrieu.com", "Netboot.xyz"),
        ("open-speed-test.albandrieu.com", "OpenSpeedTest"),
        ("speedtest.albandrieu.com", "Speedtest Tracker"),
    ],
)
def test_exact_hostname_has_canonical_display_name(hostname: str, label: str) -> None:
    url = f"https://{hostname}/healthz"
    item = row_ui_metadata([url])
    assert item["display_label"] == label
    assert item["name"] == label
    assert item["href"] == url
    assert item["tunnel_url"] == url


def test_unknown_names_remain_unchanged_and_no_subdomain_suffix_collision() -> None:
    url = "https://immmich.albandrieu.com/"
    assert row_ui_metadata([url])["display_label"] == "immmich"
    other = "https://service.example.org/"
    assert row_ui_metadata([other], homelab_name_by_tunnel={other: "Private Test"})["name"] == "Private Test"


@pytest.mark.asyncio
async def test_retired_openarchiver_never_triggers_probes(monkeypatch: pytest.MonkeyPatch) -> None:
    async def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("retired entries must not launch HTTP or TLS probes")

    monkeypatch.setattr("nabla.api.sickz_checks._probe_url", forbidden)
    monkeypatch.setattr("nabla.api.sickz_checks.probe_https_tls_trusted", forbidden)
    url = "https://openarchiver.albandrieu.com/"
    result = await _probe_alias_group([url])
    assert result["skipped"] is True
    assert result["state"] == "retired"
    assert result["lifecycle_state"] == "retired"
    assert result["reachable"] is None
    assert result["aliases_probed"] == []
    assert result["alias_results"][url]["skipped"] is True
    lan = _internal_skip_checks([[url]], _RowMaps())
    assert lan[url]["lifecycle_state"] == "retired"
    assert lan[url]["state"] == "retired"


def test_retired_lifecycle_from_catalog_is_carried_without_changing_probe_url() -> None:
    source = {
        "entities": [
            {
                "entityRef": "component:default/example",
                "metadata": {
                    "name": "example",
                    "title": "Example Archived",
                    "labels": {"albandrieu.com/operational-state": "retired"},
                },
                "x-nabla": {
                    "exposure": [
                        {
                            "name": "lan",
                            "visibility": "lan",
                            "protocol": "HTTPS",
                            "hostnames": ["example.albandrieu.com"],
                        },
                    ],
                },
            },
        ],
    }
    groups, names, policies = sickz_targets(routes_from_catalog(source))
    assert groups == [["https://example.albandrieu.com/"]]
    assert names["https://example.albandrieu.com/"] == "Example Archived"
    assert policies["https://example.albandrieu.com/"]["lifecycle_state"] == "retired"
    assert policies["https://example.albandrieu.com/"]["expected_reachable"] is False
    row = row_ui_metadata(groups[0], homelab_policy_by_tunnel=policies)
    assert row["lifecycle_state"] == "retired"


@pytest.mark.parametrize(
    "url",
    [
        "http://172.17.0.24:30116/",
        "https://172.17.0.24:30117/",
        "https://open-speed-test.albandrieu.com/",
    ],
)
@pytest.mark.asyncio
async def test_retired_open_speedtest_is_named_and_never_probed(url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    async def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("manual-only OpenSpeedTest must never be probed")

    monkeypatch.setattr("nabla.api.sickz_checks._probe_url", forbidden)
    monkeypatch.setattr("nabla.api.sickz_checks.probe_https_tls_trusted", forbidden)
    meta = row_ui_metadata([url])
    assert meta["display_label"] == "OpenSpeedTest"
    assert meta["lifecycle_state"] == "retired"
    result = await _probe_alias_group([url])
    assert result["skipped"] is True
    assert result["state"] == "retired"
    assert result["reachable"] is None
    assert result["aliases_probed"] == []
    internal = _internal_skip_checks([[url]], _RowMaps())
    assert internal[url]["state"] == "retired"


@pytest.mark.asyncio
async def test_retired_uninstalled_netboot_xyz_never_probed(monkeypatch: pytest.MonkeyPatch) -> None:
    async def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("retired Netboot.xyz must never be probed")

    monkeypatch.setattr("nabla.api.sickz_checks._probe_url", forbidden)
    monkeypatch.setattr("nabla.api.sickz_checks.probe_https_tls_trusted", forbidden)
    url = "https://netbootxyz.albandrieu.com/"
    row = row_ui_metadata([url])
    assert row["display_label"] == "Netboot.xyz"
    assert row["lifecycle_state"] == "retired"
    result = await _probe_alias_group([url])
    assert result["skipped"] is True
    assert result["state"] == "retired"
    assert result["aliases_probed"] == []
