"""Display metadata helpers for ``/sickz`` probe rows."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from nabla.api.sickz_pfsense import pfsense_canonical_href
from nabla.config_settings import _ALBANDRIEU_PUBLIC_DOMAIN_SUFFIX

_ALBANDRIEU_COM = f".{_ALBANDRIEU_PUBLIC_DOMAIN_SUFFIX}"
# Canonical UI names for public hostnames. Exact-host matches only: stable
# service IDs and actual probe URLs are never rewritten.
_CANONICAL_SERVICE_LABELS = {
    "login.albandrieu.com": "Login Honeypot (Project Honey Pot)",
    "immich.albandrieu.com": "Immich",
    "reactive.albandrieu.com": "Reactive Resume",
    "netbootxyz.albandrieu.com": "Netboot.xyz",
    "open-speed-test.albandrieu.com": "OpenSpeedTest",
    "speedtest.albandrieu.com": "Speedtest Tracker",
}
# Retirement is an operator lifecycle decision, not a failed probe. This
# compatibility hint covers older packaged Backstage snapshots until a fresh
# catalogRevision carrying the retired label reaches the observer.
_RETIRED_HOSTS = frozenset({"openarchiver.albandrieu.com", "open-speed-test.albandrieu.com", "netbootxyz.albandrieu.com"})
# Historical explicit TrueNAS endpoints until the catalog-v2 revision is deployed.
# Limit the fallback to the recorded appliance and ports; never retire arbitrary LAN services.
_RETIRED_TRUE_NAS_ENDPOINTS = frozenset({("172.17.0.24", 30116), ("172.17.0.24", 30117)})
_ICON_FILENAME_RE = re.compile(
    r"^[a-z0-9][a-z0-9._-]*\.svg\Z",
    re.IGNORECASE,
)


def _validate_icon_filename(name: str) -> str:
    value = name.strip()
    if _ICON_FILENAME_RE.match(value):
        return value
    return "homepage.svg"


def _ipv4_host(host: str) -> bool:
    parts = host.split(".")
    if len(parts) != 4:
        return False
    try:
        return all(0 <= int(part) <= 255 for part in parts)
    except ValueError:
        return False


def _short_label_for_url(url: str) -> str:
    raw = url.strip()
    parsed = urlparse(raw)
    host = (parsed.hostname or "").strip().lower()
    port = parsed.port
    if not host:
        tail = re.sub(r"^https?://", "", raw, flags=re.I)
        return (tail[:48] + "…") if len(tail) > 48 else tail
    display = host.removesuffix(_ALBANDRIEU_COM)
    if port and port not in (80, 443):
        return f"{display}:{port}"
    return display


def _display_label(urls: list[str]) -> str:
    if not urls:
        return "target"
    return " · ".join(_short_label_for_url(url) for url in urls)


def _row_href(urls: list[str]) -> str:
    return urls[0].strip() if urls else ""


def _canonical_https_tunnel_key(url: str) -> str:
    value = url.strip()
    if not value.lower().startswith("https://"):
        return value
    return value.rstrip("/") + "/"


def _homelab_icon_src_for_urls(
    urls: list[str],
    homelab_icon_by_tunnel: dict[str, str] | None,
) -> str | None:
    if not homelab_icon_by_tunnel:
        return None
    for raw in urls:
        hit = homelab_icon_by_tunnel.get(_canonical_https_tunnel_key(raw))
        if hit:
            return hit
    return None


def _homelab_service_name_for_urls(
    urls: list[str],
    homelab_name_by_tunnel: dict[str, str] | None,
) -> str | None:
    if not homelab_name_by_tunnel:
        return None
    for raw in urls:
        hit = homelab_name_by_tunnel.get(_canonical_https_tunnel_key(raw))
        if hit:
            return hit
    return None


def _icon_filename(urls: list[str]) -> str:
    if not urls:
        return _validate_icon_filename("homepage.svg")
    parsed = urlparse(urls[0].strip())
    if parsed.port == 10443:
        return _validate_icon_filename("pfsense.svg")
    host = (parsed.hostname or "").strip().lower()
    if _ipv4_host(host):
        return _validate_icon_filename("pfsense.svg")
    return _validate_icon_filename("homepage.svg")


def row_href(urls: list[str]) -> str:
    """Return the primary URL for a logical probe group."""
    return _row_href(urls)


def row_ui_metadata(
    urls: list[str],
    homelab_icon_by_tunnel: dict[str, str] | None = None,
    homelab_name_by_tunnel: dict[str, str] | None = None,
    homelab_policy_by_tunnel: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build stable UI metadata without mixing it with network probing."""
    pf_href = pfsense_canonical_href(urls)
    if pf_href is not None:
        return {
            "display_label": "PfSense",
            "name": "PfSense",
            "href": pf_href,
            "tunnel_url": pf_href,
            "icon_filename": _validate_icon_filename("pfsense.svg"),
        }
    href = _row_href(urls).strip()
    catalog_name = _homelab_service_name_for_urls(
        urls,
        homelab_name_by_tunnel,
    )
    hosts = {(urlparse(raw.strip()).hostname or "").lower() for raw in urls}
    preferred = next(
        (label for host, label in _CANONICAL_SERVICE_LABELS.items() if host in hosts),
        None,
    )
    host_ports = {(urlparse(raw.strip()).hostname or "", urlparse(raw.strip()).port) for raw in urls}
    retired_open_speedtest_endpoint = bool(host_ports & _RETIRED_TRUE_NAS_ENDPOINTS)
    if retired_open_speedtest_endpoint and preferred is None:
        preferred = "OpenSpeedTest"
    display = preferred or catalog_name or _display_label(urls)
    icon_src = _homelab_icon_src_for_urls(urls, homelab_icon_by_tunnel)
    base: dict[str, Any] = {
        "display_label": display,
        "href": href,
        "tunnel_url": href,
        "icon_filename": _icon_filename(urls),
    }
    if catalog_name or preferred:
        base["name"] = display
    if icon_src:
        base["icon_src"] = icon_src
    if homelab_policy_by_tunnel:
        for raw in urls:
            policy = homelab_policy_by_tunnel.get(
                _canonical_https_tunnel_key(raw),
            )
            if policy:
                base.update(policy)
                break
    if hosts & _RETIRED_HOSTS or retired_open_speedtest_endpoint or base.get("lifecycle_state") == "retired":
        base["lifecycle_state"] = "retired"
        base["operational_state"] = "retired"
    return base
