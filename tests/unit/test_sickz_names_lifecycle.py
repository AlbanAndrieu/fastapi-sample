"""Display names and retirement come from the Backstage catalog, not code constants."""

from __future__ import annotations

import pytest

from nabla.api.catalog_routes import routes_from_catalog, sickz_targets
from nabla.api.sickz_checks import _RowMaps, _internal_skip_checks, _probe_alias_group
from nabla.api.sickz_row_metadata import row_ui_metadata
from nabla.api.site_architecture_catalog import load_catalog_snapshot


@pytest.fixture(scope="module")
def catalog_maps() -> _RowMaps:
    """Row maps built from the packaged catalog snapshot, like the live observer."""
    groups, names, policies = sickz_targets(routes_from_catalog(load_catalog_snapshot()))
    assert groups
    return _RowMaps(name_by_tunnel=names, policy_by_tunnel=policies)


def _group(url: str, maps: _RowMaps) -> list[str]:
    assert url in (maps.name_by_tunnel or {}), f"{url} missing from the catalog snapshot"
    return [url]


@pytest.mark.parametrize(
    ("url", "label"),
    [
        ("https://login.albandrieu.com/healthz", "Login Honeypot (Project Honey Pot)"),
        ("https://immich.albandrieu.com/api/server/ping", "Immich"),
        ("https://reactive.albandrieu.com/api/health", "Reactive Resume"),
        ("https://speedtest.albandrieu.com/", "Speedtest Tracker"),
    ],
)
def test_catalog_title_is_the_display_name(url: str, label: str, catalog_maps: _RowMaps) -> None:
    item = row_ui_metadata(_group(url, catalog_maps), *catalog_maps)
    # Entities with several exposures get the route suffix from the catalog, e.g. " - (public)".
    assert item["display_label"] == catalog_maps.name_by_tunnel[url]
    assert item["display_label"].startswith(label)
    assert item["name"] == item["display_label"]
    assert item["href"] == url


def test_without_catalog_name_the_host_label_is_unchanged() -> None:
    assert row_ui_metadata(["https://immmich.albandrieu.com/"])["display_label"] == "immmich"
    # No code-level alias: without the catalog, a host keeps its plain label.
    assert row_ui_metadata(["https://login.albandrieu.com/"])["display_label"] == "login"
    other = "https://service.example.org/"
    assert row_ui_metadata([other], homelab_name_by_tunnel={other: "Private Test"})["name"] == "Private Test"


@pytest.mark.parametrize(
    "url",
    [
        "https://openarchiver.albandrieu.com/",
        "https://open-speed-test.albandrieu.com/",
        "https://netbootxyz.albandrieu.com/",
    ],
)
@pytest.mark.asyncio
async def test_catalog_retired_services_are_never_probed(url: str, catalog_maps: _RowMaps, monkeypatch: pytest.MonkeyPatch) -> None:
    async def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("retired entries must not launch HTTP or TLS probes")

    monkeypatch.setattr("nabla.api.sickz_checks._probe_url", forbidden)
    monkeypatch.setattr("nabla.api.sickz_checks.probe_https_tls_trusted", forbidden)
    group = _group(url, catalog_maps)
    meta = row_ui_metadata(group, *catalog_maps)
    assert meta["lifecycle_state"] == "retired"
    assert meta["operational_state"] == "retired"
    result = await _probe_alias_group(group, *catalog_maps)
    assert result["skipped"] is True
    assert result["state"] == "retired"
    assert result["reachable"] is None
    assert result["aliases_probed"] == []
    assert result["alias_results"][url]["skipped"] is True
    assert _internal_skip_checks([group], catalog_maps)[url]["state"] == "retired"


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
