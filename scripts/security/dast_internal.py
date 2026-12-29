"""Guard the opt-in synthetic Docker DAST fixture; never change network configuration."""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path

try:
    from dast_profiles import FIXTURE_LABEL, FIXTURE_VALUE, INTERNAL_NETWORK, INTERNAL_ORIGIN
except ModuleNotFoundError:
    from scripts.security.dast_profiles import FIXTURE_LABEL, FIXTURE_VALUE, INTERNAL_NETWORK, INTERNAL_ORIGIN

DOCKER_ID = re.compile(r"[a-f0-9]{64}")
FIXTURE_MEMBERS = {
    "dast-target": frozenset(),
    "dast-db": frozenset({"/var/lib/postgresql/data"}),
    "dast-redis": frozenset({"/data"}),
}


def require_manual(environ: Mapping[str, str], confirmed: bool) -> None:
    if not confirmed or environ.get("AGENT_EXECUTION_MODE") != "workstation" or any(environ.get(key) for key in ("CI", "GITHUB_ACTIONS", "GITHUB_RUN_ID")):
        raise ValueError("DAST_INTERNAL_REQUIRES_MANUAL_APPROVAL")


def new_report_dir(path: Path, root: Path) -> Path:
    """Never place internal evidence in an external CI artifact directory."""
    if not path.is_absolute() or path.resolve() != path or path.is_relative_to(root.resolve()):
        raise ValueError("DAST_INTERNAL_PRIVATE_DIR_REQUIRED")
    # Exclusive creation: never promote an existing or stale report.
    path.mkdir(mode=0o700, parents=False, exist_ok=False)
    return path


def _inspect(arguments: list[str]):
    result = subprocess.run(
        ["docker", *arguments],
        check=True,
        text=True,
        capture_output=True,
        timeout=15,
    )
    return json.loads(result.stdout)


def _require_fixture_network(network: object) -> tuple[str, dict[str, str]]:
    if not isinstance(network, dict):
        raise ValueError("DAST_INTERNAL_NETWORK_INVALID")
    network_id = network.get("Id", "")
    labels = network.get("Labels") or {}
    members = network.get("Containers") or {}
    if (
        not isinstance(network_id, str)
        or not DOCKER_ID.fullmatch(network_id)
        or network.get("Name") != INTERNAL_NETWORK
        or network.get("Driver") != "bridge"
        or network.get("Internal") is not True
        or labels.get(FIXTURE_LABEL) != FIXTURE_VALUE
        or not 1 <= len(members) <= len(FIXTURE_MEMBERS)
    ):
        raise ValueError("DAST_INTERNAL_NETWORK_INVALID")
    identities = {}
    for container_id, member in members.items():
        name = member.get("Name")
        if not DOCKER_ID.fullmatch(container_id) or name not in FIXTURE_MEMBERS or name in identities:
            raise ValueError("DAST_INTERNAL_FIXTURE_INVALID")
        identities[name] = container_id
    if "dast-target" not in identities:
        raise ValueError("DAST_INTERNAL_FIXTURE_INVALID")
    return network_id, identities


def _fixture_mounts_allowed(container: dict, name: str) -> bool:
    mounts = container.get("mounts") or []
    return all(mount.get("Type") == "tmpfs" and mount.get("Destination") in FIXTURE_MEMBERS[name] for mount in mounts)


def _require_fixture_container(container: dict, network_id: str, name: str = "dast-target") -> None:
    networks = container.get("networks") or {}
    if (
        set(networks) != {INTERNAL_NETWORK}
        or networks[INTERNAL_NETWORK].get("NetworkID") != network_id
        or container.get("labels", {}).get(FIXTURE_LABEL) != FIXTURE_VALUE
        or container.get("privileged") is not False
        or container.get("ports")
        or not _fixture_mounts_allowed(container, name)
        or container.get("capAdd")
        or container.get("devices")
        or container.get("running") is not True
    ):
        raise ValueError("DAST_INTERNAL_FIXTURE_INVALID")


def verify_network() -> tuple[str, tuple[tuple[str, str], ...]]:
    """Inspect only the required fields, never log secrets or attach a scanner."""
    try:
        networks = _inspect(["network", "inspect", INTERNAL_NETWORK])
        if not isinstance(networks, list) or len(networks) != 1:
            raise ValueError("DAST_INTERNAL_NETWORK_INVALID")
        network_id, identities = _require_fixture_network(networks[0])
        fields = (
            '{"networks":{{json .NetworkSettings.Networks}},'
            '"labels":{{json .Config.Labels}},'
            '"privileged":{{json .HostConfig.Privileged}},'
            '"ports":{{json .HostConfig.PortBindings}},'
            '"mounts":{{json .Mounts}},'
            '"capAdd":{{json .HostConfig.CapAdd}},'
            '"devices":{{json .HostConfig.Devices}},'
            '"running":{{json .State.Running}}}'
        )
        for name, container_id in identities.items():
            container = _inspect(["inspect", "--format", fields, container_id])
            _require_fixture_container(container, network_id, name)
        return network_id, tuple(sorted(identities.items()))
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AttributeError, KeyError):
        # Docker diagnostics and inspected values are not public evidence.
        raise ValueError("DAST_INTERNAL_ISOLATION_NOT_VERIFIED") from None


# This Python probe runs inside the existing ZAP image, on the same inspected
# private network. It does not use ambient proxy settings, redirects or tokens.
PROBE = r"""
import json
import sys
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

origin, paths, headers = sys.argv[1:]
opener = build_opener(ProxyHandler({}), NoRedirect())
for path, marker in json.loads(paths):
    with opener.open(Request(origin + path, headers=json.loads(headers)), timeout=15) as response:
        if response.status != 200 or any(name in response.headers for name in ("cf-mitigated", "x-vercel-mitigated", "Retry-After", "WWW-Authenticate")):
            raise ValueError("blocked")
        content = response.read(2_000_001)
    if len(content) > 2_000_000:
        raise ValueError("response exceeds budget")
    if marker:
        if marker.encode() not in content:
            raise ValueError("wrong fixture")
    else:
        spec = json.loads(content)
        if not isinstance(spec.get("openapi"), str) or not isinstance(spec.get("paths"), dict):
            raise ValueError("invalid OpenAPI")
        stack = [spec]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                if "$ref" in node and (not isinstance(node["$ref"], str) or not node["$ref"].startswith("#/")):
                    raise ValueError("non-local OpenAPI reference")
                for server in node.get("servers", []):
                    if not isinstance(server, dict) or server.get("url") not in ("/", origin):
                        raise ValueError("foreign OpenAPI server")
                stack.extend(node.values())
            elif isinstance(node, list):
                stack.extend(node)
"""


def preflight_internal(image: str, network_id: str, targets: list[tuple[str, str | None]], headers: dict[str, str]) -> None:
    if not DOCKER_ID.fullmatch(network_id):
        raise ValueError("DAST_INTERNAL_NETWORK_INVALID")
    try:
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--pull=never",
                "--network",
                network_id,
                "--entrypoint",
                "python3",
                image,
                "-c",
                PROBE,
                INTERNAL_ORIGIN,
                json.dumps(targets),
                json.dumps(headers),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=65,
        )
    except (OSError, subprocess.SubprocessError):
        raise ValueError("DAST_INTERNAL_PREFLIGHT_BLOCKED") from None
