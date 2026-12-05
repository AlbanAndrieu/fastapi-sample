"""OWNER-only, read-only H05 version evidence: catalog, TrueNAS, LTS, Renovate.

Only revision-verified Backstage V2 may supply declared images and lifecycle
products. No heuristics from display names, no implicit latest=LTS and no writes.
"""

from __future__ import annotations

import asyncio
import os
import re
import time
from collections import Counter
from typing import Any

import httpx

from nabla.api.homelab_runtime import fetch_truenas_runtime, match_runtime_binding
from nabla.api.homelab_runtime_models import TrueNASRuntimeSnapshot
from nabla.api.homelab_declared import RuntimeBinding
from nabla.api.site_architecture_catalog import fetch_catalog_v2_source

_GITHUB = "https://api.github.com/repos/AlbanAndrieu/nabla-compose"
_EOL = "https://endoflife.date/api/v1/products"
_CACHE_TTL = 900
_MAX_RENOVATE_PRS = 20
_PRODUCT = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_IMAGE = re.compile(
    r"^(?P<repo>[a-zA-Z0-9._/-]+)(?::(?P<tag>[a-zA-Z0-9._-]+))?(?:@(?P<digest>sha256:[a-f0-9]{64}))?$",
)
_DEFAULT_TAG = re.compile(r"\$\{[A-Z_][A-Z_0-9]*:-([a-zA-Z0-9._-]+)\}")
_VERSION = re.compile(r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?$")
_source_cache: tuple[float, dict[str, Any]] | None = None
_source_lock = asyncio.Lock()


def _image(value: object) -> tuple[str, str, str] | None:
    """Only deterministic Compose image references; floating vars are UNKNOWN."""
    if not isinstance(value, str) or not value.strip():
        return None
    resolved = _DEFAULT_TAG.sub(lambda match: match.group(1), value.strip())
    if "$" in resolved or len(resolved) > 250:
        return None
    parsed = _IMAGE.fullmatch(resolved)
    if parsed is None:
        return None
    tag = parsed.group("tag") or ""
    digest = parsed.group("digest") or ""
    if not digest and tag.lower() in {
        "latest", "main", "main-stable", "stable", "edge", "nightly",
    }:
        return None
    repository = parsed.group("repo").lower()
    if repository.startswith("docker.io/library/"):
        repository = repository.removeprefix("docker.io/library/")
    elif repository.startswith("docker.io/"):
        repository = repository.removeprefix("docker.io/")
    return repository, tag, digest


def _version(tag: str) -> tuple[int, int, int] | None:
    match = _VERSION.fullmatch(tag)
    if match is None:
        return None
    return tuple(int(part or 0) for part in match.groups())


def _catalog_comparison(declared: object, observed: object, stale: bool) -> str:
    if stale:
        return "stale"
    desired, actual = _image(declared), _image(observed)
    if desired is None or actual is None:
        return "unknown"
    if desired[0] != actual[0]:
        return "drift"
    if desired[2] and actual[2]:
        return "match" if desired[2] == actual[2] else "drift"
    if desired[2] or actual[2] or not desired[1] or not actual[1]:
        return "unknown"  # tag vs digest needs registry resolution
    return "match" if desired[1] == actual[1] else "drift"


def _lts_comparison(
    observed: object, release: dict[str, Any] | None, stale: bool,
) -> str:
    if stale:
        return "stale"
    if release is None:
        return "unknown"
    if release.get("available") is False:
        return "not_applicable"  # product has no maintained LTS cycles
    actual = _image(observed)
    expected = release.get("version")
    if actual is None or not isinstance(expected, str):
        return "unknown"
    if actual[1].lstrip("v") == expected.lstrip("v"):
        return "current"
    a, e = _version(actual[1]), _version(expected)
    if a is None or e is None:
        return "unknown"
    return "behind" if a < e else "different"  # newer is not necessarily supported


def _latest_lts(payload: object) -> dict[str, Any] | None:
    """endoflife.date API v1: only maintained, explicit isLts release cycles."""
    if not isinstance(payload, dict) or not isinstance(payload.get("result"), dict):
        return None
    releases = payload["result"].get("releases")
    if not isinstance(releases, list) or len(releases) > 150:
        return None
    eligible: list[tuple[tuple[int, int, int], str]] = []
    for item in releases:
        if not isinstance(item, dict) or item.get("isLts") is not True:
            continue
        if item.get("isEol") is True or item.get("isMaintained") is False:
            continue
        latest = item.get("latest")
        name = latest.get("name") if isinstance(latest, dict) else None
        parsed = _version(name) if isinstance(name, str) else None
        if parsed is not None:
            eligible.append((parsed, name))
    if eligible:
        return {"available": True, "version": max(eligible)[1]}
    return {"available": False} if releases else None


def _renovate_login(login: object) -> bool:
    if not isinstance(login, str) or not login.endswith("[bot]"):
        return False
    name = login[:-5].lower()
    return name == "renovate" or name.endswith("-renovate")


def _renovate_candidates(
    prs: list[dict[str, Any]] | None,
    *,
    complete: bool,
) -> tuple[dict[str, list[dict[str, object]]], bool]:
    """PRs are enriched with approved files; never infer a service from a title."""
    matched: dict[str, list[dict[str, object]]] = {}
    if prs is None:
        return matched, False
    for pr in prs:
        url = pr.get("url")
        files = pr.get("files")
        if not isinstance(url, str) or not isinstance(files, list):
            complete = False
            continue
        for file in files:
            if not isinstance(file, dict):
                continue
            path = file.get("filename")
            if not isinstance(path, str) or not re.fullmatch(
                r"apps/[a-z0-9_-]+/compose\.ya?ml", path,
            ):
                continue
            patch = file.get("patch")
            image_repos = set()
            if isinstance(patch, str):
                for line in patch.splitlines():
                    if line[:1] not in ("+", "-") or line.startswith(("+++", "---")):
                        continue
                    image_match = re.search(
                        r"\bimage:\s+([a-zA-Z0-9._/-]+)(?=[:@\s]|$)", line,
                    )
                    if image_match:
                        image_repos.add(image_match.group(1).lower())
            matched.setdefault(path, []).append(
                {
                    "url": url,
                    "imageRepos": image_repos,
                    "patchKnown": isinstance(patch, str),
                },
            )
    return matched, complete


async def _fetch_sources(products: set[str]) -> dict[str, Any]:
    """Bounded optional GitHub/EndOfLife reads, cached across owner requests."""
    global _source_cache
    now = time.monotonic()
    if (
        _source_cache is not None
        and now < _source_cache[0]
        and products <= set(_source_cache[1]["lts"])
    ):
        return _source_cache[1]
    async with _source_lock:
        now = time.monotonic()
        if (
            _source_cache is not None
            and now < _source_cache[0]
            and products <= set(_source_cache[1]["lts"])
        ):
            return _source_cache[1]
        headers = {"Accept": "application/vnd.github+json"}
        # Dedicated read-only token; do not reuse GitHub webhook or write-capable keys.
        token = os.getenv("HOMELAB_VERSION_GITHUB_READ_TOKEN", "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        prs: list[dict[str, Any]] | None = None
        complete = False
        lts: dict[str, dict[str, Any] | None] = {}
        async with httpx.AsyncClient(timeout=3.0, follow_redirects=False) as client:
            try:
                reply = await client.get(
                    f"{_GITHUB}/pulls",
                    params={"state": "open", "per_page": 100},
                    headers=headers,
                )
                reply.raise_for_status()
                candidates = reply.json()
                if isinstance(candidates, list):
                    bots = [
                        row
                        for row in candidates
                        if isinstance(row, dict)
                        and isinstance(row.get("user"), dict)
                        and _renovate_login(row["user"].get("login"))
                    ]
                    complete = len(candidates) < 100 and len(bots) <= _MAX_RENOVATE_PRS
                    prs = []
                    for row in bots[:_MAX_RENOVATE_PRS]:
                        number = row.get("number")
                        if type(number) is not int or number <= 0:
                            complete = False
                            continue
                        file_reply = await client.get(
                            f"{_GITHUB}/pulls/{number}/files",
                            params={"per_page": 100},
                            headers=headers,
                        )
                        if file_reply.status_code != 200:
                            complete = False
                            continue
                        files = file_reply.json()
                        if not isinstance(files, list) or len(files) == 100:
                            complete = False
                            continue
                        prs.append(
                            {
                                "url": f"https://github.com/AlbanAndrieu/nabla-compose/pull/{number}",
                                "files": files,
                            },
                        )
            except (httpx.HTTPError, ValueError, TypeError):
                prs = None
                complete = False

            async def get_lts(product: str) -> tuple[str, dict[str, Any] | None]:
                try:
                    response = await client.get(
                        f"{_EOL}/{product}/",
                        headers={"Accept": "application/json"},
                    )
                    response.raise_for_status()
                    return product, _latest_lts(response.json())
                except (httpx.HTTPError, ValueError, TypeError):
                    return product, None

            if products:
                lts = dict(
                    await asyncio.gather(*(get_lts(p) for p in sorted(products)[:12])),
                )
        value = {"prs": prs, "complete": complete, "lts": lts}
        _source_cache = (time.monotonic() + _CACHE_TTL, value)
        return value


def project_version_report(
    catalog: dict[str, Any],
    runtime: TrueNASRuntimeSnapshot,
    *,
    renovate_prs: list[dict[str, Any]] | None,
    renovate_complete: bool,
    lts: dict[str, dict[str, Any] | None],
) -> dict[str, Any]:
    """Deterministic, fail-closed join on complete entityRef and runtime binding."""
    prs_by_file, complete = _renovate_candidates(
        renovate_prs, complete=renovate_complete,
    )
    services: list[dict[str, Any]] = []
    for entity in catalog.get("entities", []):
        if not isinstance(entity, dict) or entity.get("kind") not in {
            "Component",
            "Resource",
            "API",
        }:
            continue
        ref = entity.get("entityRef")
        extension = entity.get("x-nabla") or {}
        binding_data = extension.get("runtime") or {}
        if (
            not isinstance(ref, str)
            or not isinstance(binding_data, dict)
            or binding_data.get("provider") != "truenas-app"
        ):
            continue
        try:
            binding = RuntimeBinding.model_validate(
                {
                    key: value
                    for key, value in binding_data.items()
                    if key in {"provider", "appId", "containerService", "networks"}
                },
            )
        except ValueError:
            continue
        matches = (
            [
                (app, container)
                for app in runtime.apps
                for ok, container in [match_runtime_binding(app, binding)]
                if ok
            ]
            if runtime.reachable
            else []
        )
        ambiguous = len(matches) > 1
        app, container = matches[0] if len(matches) == 1 else (None, None)
        declared = binding_data.get("image")
        observed = container.image if container is not None else None
        source = binding_data.get("source")
        path = source.split("#", 1)[0] if isinstance(source, str) else ""
        policy = extension.get("releasePolicy") or {}
        product = policy.get("ltsProduct") if isinstance(policy, dict) else None
        if not isinstance(product, str) or not _PRODUCT.fullmatch(product):
            product = None
        state = (
            "unknown"
            if ambiguous or app is None or not runtime.reachable
            else _catalog_comparison(declared, observed, runtime.stale)
        )
        lts_result = (
            "unknown"
            if ambiguous or app is None
            else _lts_comparison(
                observed, lts.get(product) if product else None, runtime.stale,
            )
        )
        candidates = prs_by_file.get(path, [])
        repo = (_image(declared) or _image(observed) or ("", "", ""))[0]
        exact = [pr for pr in candidates if repo and repo in pr["imageRepos"]]
        possible = [pr for pr in candidates if not pr["patchKnown"] or not repo]
        renovate = (
            "pending" if exact else "unknown" if possible or not complete else "none"
        )
        # Link only to a PR with image evidence, not another service in one Compose.
        links = sorted({str(pr["url"]) for pr in exact})[:3]
        services.append(
            {
                "entityRef": ref,
                "serviceId": ref.split("/", 1)[1],
                "name": str(
                    (entity.get("metadata") or {}).get("title")
                    or (entity.get("metadata") or {}).get("name")
                    or ref,
                ),
                "catalogSource": path,
                "appState": app.state if app is not None else None,
                "declaredImage": (
                    declared if isinstance(declared, str) and _image(declared) else None
                ),
                "observedImage": observed if _image(observed) else None,
                "catalogVersionState": state,
                "ltsVersion": (
                    (lts[product] or {}).get("version")
                    if product and product in lts
                    else None
                ),
                "ltsState": lts_result,
                "ltsSource": f"{_EOL}/{product}/" if product else None,
                "renovateState": renovate,
                "renovatePrs": links,
            },
        )
    counts = Counter(item["catalogVersionState"] for item in services)
    lts_counts = Counter(item["ltsState"] for item in services)
    renovate_counts = Counter(item["renovateState"] for item in services)
    return {
        "schemaVersion": 1,
        "model": "homelab-service-version-drift",
        "catalogRevision": catalog.get("catalogRevision"),
        "observedAt": runtime.observed_at,
        "runtimeStale": runtime.stale,
        "renovateEvidenceComplete": complete,
        "summary": {
            "services": len(services),
            "catalogDrift": counts["drift"],
            "catalogUnknown": counts["unknown"] + counts["stale"],
            "ltsBehind": lts_counts["behind"],
            "ltsUnknown": lts_counts["unknown"] + lts_counts["stale"],
            "renovatePending": renovate_counts["pending"],
            "renovateUnknown": renovate_counts["unknown"],
        },
        "services": sorted(services, key=lambda row: row["entityRef"]),
    }


async def build_service_version_report() -> dict[str, Any]:
    """No unauthenticated route may invoke this private multi-provider reader."""
    catalog, runtime = await asyncio.gather(
        fetch_catalog_v2_source(), fetch_truenas_runtime(),
    )
    products = {
        str((entity.get("x-nabla") or {}).get("releasePolicy", {}).get("ltsProduct"))
        for entity in catalog.get("entities", [])
        if isinstance(entity, dict)
        and isinstance((entity.get("x-nabla") or {}).get("releasePolicy"), dict)
    }
    products = {p for p in products if _PRODUCT.fullmatch(p)}
    sources = await _fetch_sources(products)
    return project_version_report(
        catalog,
        runtime,
        renovate_prs=sources["prs"],
        renovate_complete=sources["complete"],
        lts=sources["lts"],
    )
