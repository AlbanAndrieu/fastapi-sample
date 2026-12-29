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
from datetime import datetime, timedelta, timezone
from collections.abc import Awaitable, Callable
from typing import Any, cast

import httpx

from nabla.api.homelab_runtime import fetch_truenas_runtime, match_runtime_binding
from nabla.api.homelab_runtime_models import TrueNASRuntimeSnapshot
from nabla.api.homelab_declared import RuntimeBinding
from nabla.api.platform_health_diagnostics import utc_now
from nabla.api.site_architecture_catalog import fetch_catalog_v2_source
from nabla.api.service_lifecycle import lifecycle_evidence, lts_policy_state, support_state
from nabla.json_shapes import as_dict

_GITHUB = "https://api.github.com/repos/AlbanAndrieu/nabla-compose"
_EOL = "https://endoflife.date/api/v1/products"
_CACHE_TTL = 900
# Cloud (WAN) ne joint pas TrueNAS : 3 tentatives d'environ 10 s chacune (19/12, ~32 s)
# dépassaient le délai des clients. Le rapport répond alors sans runtime, marqué injoignable.
_RUNTIME_WAIT_SECONDS = 8.0
_MAX_RENOVATE_PRS = 20
_MAX_LTS_PRODUCTS = 64
_PRODUCT = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_IMAGE = re.compile(
    r"^(?P<repo>[a-zA-Z0-9._/-]+)(?::(?P<tag>[a-zA-Z0-9._-]+))?(?:@(?P<digest>sha256:[a-f0-9]{64}))?$",
)
# Défaut Compose : tag seul, ou référence épinglée « repo:tag@sha256:… » ; jamais de « $ » ni de « } ».
_DEFAULT_TAG = re.compile(r"\$\{[A-Z_][A-Z_0-9]*:-([a-zA-Z0-9._/:@-]+)\}")
_VERSION = re.compile(r"^v?(\d+)(?:\.(\d+))?(?:\.(\d+))?$")
_source_cache: dict[str, Any] = {"expires_at": 0.0, "value": None}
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
        "latest",
        "main",
        "main-stable",
        "stable",
        "edge",
        "nightly",
    }:
        return None
    return _normalized_repository(parsed.group("repo")), tag, digest


def _normalized_repository(repository: str) -> str:
    """Normalise la même identité Docker Hub pour les images et les diffs."""
    repository = repository.lower()
    first, sep, remainder = repository.partition("/")
    has_explicit_registry = bool(sep) and ("." in first or ":" in first or first == "localhost")
    if has_explicit_registry and first == "docker.io":
        if remainder.startswith("library/"):
            repository = remainder.removeprefix("library/")
        else:
            repository = remainder
    return repository


def _version(tag: str) -> tuple[int, int, int] | None:
    match = _VERSION.fullmatch(tag)
    if match is None:
        return None
    major, minor, patch = (int(part or 0) for part in match.groups())
    return major, minor, patch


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
    observed: object,
    release: dict[str, Any] | None,
    stale: bool,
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
        if not isinstance(item, dict) or type(item.get("isLts")) is not bool:
            return None
        if not item["isLts"]:
            continue
        if item.get("isEol") is True or item.get("isMaintained") is False:
            continue
        if item.get("isMaintained") is not True or item.get("isEol") is not False:
            return None
        latest = item.get("latest")
        name = latest.get("name") if isinstance(latest, dict) else None
        parsed = _version(name) if isinstance(name, str) else None
        if parsed is None or not isinstance(name, str):
            return None
        eligible.append((parsed, name))
    if eligible:
        return {"available": True, "version": max(eligible)[1]}
    return {"available": False} if releases else None


def _lts_upgrade_action(
    declared: object,
    observed: object,
    catalog_state: str,
    runtime_state: str,
) -> str:
    """Advisory only; never infer that newer/non-LTS means vulnerable or EOL."""
    if catalog_state == runtime_state == "not_applicable":
        return "not_applicable"
    desired, actual = _image(declared), _image(observed)
    if desired is None or actual is None or desired[0] != actual[0]:
        return "unknown"
    if catalog_state in {"unknown", "stale"} or runtime_state in {"unknown", "stale"}:
        return "unknown"
    if catalog_state == "different" or runtime_state == "different":
        return "branch_review"
    if catalog_state == "behind":
        return "catalog_update_review"
    if catalog_state == "current" and runtime_state == "behind":
        return "deployment_update_review"
    if catalog_state == runtime_state == "current":
        return "none"
    return "unknown"


def _renovate_login(login: object) -> bool:
    if not isinstance(login, str) or not login.endswith("[bot]"):
        return False
    name = login[:-5].lower()
    return name == "renovate" or name.endswith("-renovate")


def _image_repos_in_patch(patch: object) -> set[str]:
    """Extract image repositories only from modified Compose image statements."""
    repositories: set[str] = set()
    if not isinstance(patch, str):
        return repositories
    for line in patch.splitlines():
        if line[:1] not in ("+", "-") or line.startswith(("+++", "---")):
            continue
        match = re.search(
            r"^[+-]\s*image:\s+[\"']?([a-zA-Z0-9._/-]+)(?=[:@\s\"']|$)",
            line,
        )
        if match:
            repositories.add(_normalized_repository(match.group(1)))
    return repositories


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
                r"apps/[a-z0-9_-]+/compose\.ya?ml",
                path,
            ):
                continue
            patch = file.get("patch")
            matched.setdefault(path, []).append(
                {
                    "url": url,
                    "imageRepos": _image_repos_in_patch(patch),
                    "patchKnown": isinstance(patch, str),
                },
            )
    return matched, complete


def _cached_sources(products: set[str]) -> dict[str, Any] | None:
    """Return only fresh evidence for every requested, bounded LTS product."""
    snapshot = _source_cache.get("value")
    if not isinstance(snapshot, dict):
        return None
    expires = _source_cache.get("expires_at", 0.0)
    if not isinstance(expires, (int, float)) or time.monotonic() >= expires:
        return None
    lts = snapshot.get("lts")
    return snapshot if isinstance(lts, dict) and products <= set(lts) else None


async def _fetch_pr_files(
    client: httpx.AsyncClient,
    number: int,
    headers: dict[str, str],
) -> list[dict[str, Any]] | None:
    """Never claim complete evidence when a GitHub file page is truncated."""
    try:
        response = await client.get(
            f"{_GITHUB}/pulls/{number}/files",
            params={"per_page": 100},
            headers=headers,
        )
        response.raise_for_status()
        files = response.json()
    except (httpx.HTTPError, ValueError, TypeError):
        return None
    return files if isinstance(files, list) and len(files) < 100 else None


async def _fetch_renovate_prs(
    client: httpx.AsyncClient,
    headers: dict[str, str],
) -> tuple[list[dict[str, Any]] | None, bool]:
    """Read only open Renovate-bot PRs from the canonical Compose repository."""
    try:
        response = await client.get(
            f"{_GITHUB}/pulls",
            params={"state": "open", "per_page": 100},
            headers=headers,
        )
        response.raise_for_status()
        candidates = response.json()
    except (httpx.HTTPError, ValueError, TypeError):
        return None, False
    if not isinstance(candidates, list):
        return None, False
    bots = [row for row in candidates if isinstance(row, dict) and isinstance(row.get("user"), dict) and _renovate_login(row["user"].get("login"))]
    complete = len(candidates) < 100 and len(bots) <= _MAX_RENOVATE_PRS
    prs: list[dict[str, Any]] = []
    for row in bots[:_MAX_RENOVATE_PRS]:
        number = row.get("number")
        if type(number) is not int or number <= 0:
            complete = False
            continue
        files = await _fetch_pr_files(client, number, headers)
        if files is None:
            complete = False
            continue
        prs.append(
            {
                "url": f"https://github.com/AlbanAndrieu/nabla-compose/pull/{number}",
                "files": files,
            },
        )
    return prs, complete


def _latest_renovate_run(payload: object) -> tuple[str, int, int]:
    """Validate metadata independently of the job and step evidence."""
    runs = payload.get("workflow_runs") if isinstance(payload, dict) else None
    if not isinstance(runs, list) or len(runs) != 1:
        return "unknown", 0, 0
    run = runs[0]
    if not isinstance(run, dict) or run.get("head_branch") != "master":
        return "unknown", 0, 0
    if run.get("event") not in {"schedule", "workflow_dispatch"}:
        return "unknown", 0, 0
    created = datetime.fromisoformat(run["created_at"])
    if created.tzinfo is None:
        return "unknown", 0, 0
    age = datetime.now(timezone.utc) - created
    if age < timedelta(0) or age > timedelta(days=7):
        return "stale", 0, 0
    if run.get("status") != "completed":
        return "not_run", 0, 0
    if run.get("conclusion") != "success":
        return ("skipped" if run.get("conclusion") == "skipped" else "failed"), 0, 0
    run_id, attempt = run.get("id"), run.get("run_attempt")
    if type(run_id) is not int or run_id < 1 or type(attempt) is not int or attempt < 1:
        return "unknown", 0, 0
    return "success", run_id, attempt


def _renovate_steps_state(steps: object) -> str:
    if not isinstance(steps, list):
        return "unknown"
    for name in ("Require Renovate App credentials", "Create GitHub App token", "Renovate"):
        matches = [step for step in steps if isinstance(step, dict) and step.get("name") == name]
        if len(matches) != 1:
            return "unknown"
        if matches[0].get("conclusion") == "skipped":
            return "skipped"
        if matches[0].get("status") != "completed" or matches[0].get("conclusion") != "success":
            return "unknown"
    return "success"


def _renovate_jobs_state(payload: object) -> str:
    data = as_dict(payload)
    jobs = data.get("jobs")
    if not isinstance(jobs, list) or data.get("total_count") != len(jobs) or len(jobs) >= 100:
        return "unknown"
    matches = [job for job in jobs if isinstance(job, dict) and job.get("name") == "renovate"]
    if len(matches) != 1:
        return "unknown"
    job = matches[0]
    if job.get("status") != "completed" or job.get("conclusion") != "success":
        return "skipped" if job.get("conclusion") == "skipped" else "failed"
    return _renovate_steps_state(job.get("steps"))


async def _fetch_renovate_scan_state(
    client: httpx.AsyncClient,
    headers: dict[str, str],
) -> str:
    """Check the latest master Renovate run and its actual execution step."""
    try:
        response = await client.get(
            f"{_GITHUB}/actions/workflows/renovate.yml/runs",
            params={"branch": "master", "per_page": 1},
            headers=headers,
        )
        response.raise_for_status()
        state, run_id, attempt = _latest_renovate_run(response.json())
        if state != "success":
            return state
        jobs_response = await client.get(
            f"{_GITHUB}/actions/runs/{run_id}/attempts/{attempt}/jobs",
            params={"per_page": 100},
            headers=headers,
        )
        jobs_response.raise_for_status()
        return _renovate_jobs_state(jobs_response.json())
    except (httpx.HTTPError, KeyError, ValueError, TypeError, OverflowError):
        return "unknown"


async def _fetch_lts_product(
    client: httpx.AsyncClient,
    product: str,
) -> tuple[str, dict[str, Any] | None]:
    """Unknown on network/provider failure, never invent LTS eligibility."""
    try:
        response = await client.get(
            f"{_EOL}/{product}/",
            headers={"Accept": "application/json"},
        )
        response.raise_for_status()
        payload = response.json()
        evidence = lifecycle_evidence(payload, now=datetime.now(timezone.utc))
        return product, {**(_latest_lts(payload) or {}), **evidence} if evidence else None
    except (httpx.HTTPError, ValueError, TypeError):
        return product, None


async def _fetch_sources(products: set[str]) -> dict[str, Any]:
    """Bounded optional GitHub/EndOfLife reads, cached across owner requests."""
    limited_products = set(sorted(products)[:_MAX_LTS_PRODUCTS])
    cached = _cached_sources(limited_products)
    if cached is not None:
        return cached
    async with _source_lock:
        cached = _cached_sources(limited_products)
        if cached is not None:
            return cached
        headers = {"Accept": "application/vnd.github+json"}
        # Dedicated read-only token; do not reuse webhook or write-capable keys.
        token = os.getenv("HOMELAB_VERSION_GITHUB_READ_TOKEN", "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        async with httpx.AsyncClient(timeout=3.0, follow_redirects=False, limits=httpx.Limits(max_connections=16)) as client:
            (prs, complete), scan_state, lts_rows = await asyncio.gather(
                _fetch_renovate_prs(client, headers),
                _fetch_renovate_scan_state(client, headers),
                asyncio.gather(*(_fetch_lts_product(client, p) for p in sorted(limited_products))),
            )
        value = {"prs": prs, "complete": complete, "scan_state": scan_state, "lts": dict(lts_rows)}
        _source_cache.update(
            {"expires_at": time.monotonic() + _CACHE_TTL, "value": value},
        )
        return value


def _bound_entities(catalog: dict[str, Any], *, include_kubernetes: bool = False) -> list[tuple[dict[str, Any], str, dict[str, Any], RuntimeBinding]]:
    """Catalog entities with an explicit observed-provider binding: (entity, ref, binding data, binding)."""
    bound = []
    providers = {"truenas-app", "kubernetes"} if include_kubernetes else {"truenas-app"}
    for entity in catalog.get("entities", []):
        if not isinstance(entity, dict) or entity.get("kind") not in {"Component", "Resource", "API"}:
            continue
        ref = entity.get("entityRef")
        binding_data = (entity.get("x-nabla") or {}).get("runtime") or {}
        if not isinstance(ref, str) or not isinstance(binding_data, dict) or binding_data.get("provider") not in providers:
            continue
        try:
            binding = RuntimeBinding.model_validate(
                {key: value for key, value in binding_data.items() if key in {"provider", "appId", "containerService", "networks", "namespace", "workload"}},
            )
        except ValueError:
            continue
        bound.append((entity, ref, binding_data, binding))
    return bound


def _runtime_match(runtime: TrueNASRuntimeSnapshot, binding: RuntimeBinding) -> tuple[Any, Any, bool]:
    """(app, container, ambiguous) : une seule app correspondante, sinon rien."""
    if binding.provider != "truenas-app":
        return None, None, False
    matches = [(app, container) for app in runtime.apps for ok, container in [match_runtime_binding(app, binding)] if ok] if runtime.reachable else []
    app, container = matches[0] if len(matches) == 1 else (None, None)
    return app, container, len(matches) > 1


def observed_images(catalog: dict[str, Any], runtime: TrueNASRuntimeSnapshot) -> dict[str, str]:
    """Image observée par entityRef sur un runtime joignable et frais ; producteur du Relay."""
    if not runtime.reachable or runtime.stale:
        return {}
    images = {}
    for _entity, ref, _data, binding in _bound_entities(catalog):
        _app, container, ambiguous = _runtime_match(runtime, binding)
        if container is not None and not ambiguous and _image(container.image):
            images[ref] = container.image
    return images


def _observation(
    runtime: TrueNASRuntimeSnapshot,
    binding: RuntimeBinding,
    ref: str,
    relayed: dict[str, tuple[str, int]] | None,
    relay_fresh_seconds: int,
) -> dict[str, Any]:
    """Version observée : runtime TrueNAS direct, sinon Relay signé (Cloud), jamais inventée.

    Une image relayée de ``relay_fresh_seconds`` ou plus est « stale », jamais un pass.
    """
    app, container, ambiguous = _runtime_match(runtime, binding)
    if binding.provider == "truenas-app" and not runtime.reachable and relayed and ref in relayed:
        image, age = relayed[ref]
        return {"app": None, "present": True, "ambiguous": False, "observed": image, "stale": age >= relay_fresh_seconds, "source": "relay", "age": age}
    return {
        "app": app,
        "present": app is not None,
        "ambiguous": ambiguous,
        "observed": container.image if container is not None else None,
        "stale": runtime.stale,
        "source": "truenas" if container is not None else None,
        "age": None,
    }


def project_version_report(
    catalog: dict[str, Any],
    runtime: TrueNASRuntimeSnapshot,
    *,
    renovate_prs: list[dict[str, Any]] | None,
    renovate_complete: bool,
    lts: dict[str, dict[str, Any] | None],
    renovate_scan_state: str = "unknown",
    relayed: dict[str, tuple[str, int]] | None = None,
    relay_fresh_seconds: int = 900,
) -> dict[str, Any]:
    """Deterministic, fail-closed join on complete entityRef and runtime binding.

    ``relayed`` (Cloud) : {entityRef: (image, âge)} signés par TrueNAS, utilisés
    seulement quand le runtime n'est pas joignable d'ici. Déclarée ≠ observée.
    """
    open_pr_count = len({pr["url"] for pr in renovate_prs or [] if isinstance(pr.get("url"), str)}) if renovate_complete and renovate_prs is not None else None
    prs_by_file, complete = _renovate_candidates(
        renovate_prs,
        complete=renovate_complete,
    )
    complete = complete and renovate_scan_state == "success"
    services: list[dict[str, Any]] = []
    for entity, ref, binding_data, binding in _bound_entities(catalog, include_kubernetes=True):
        extension = entity.get("x-nabla") or {}
        seen = _observation(runtime, binding, ref, relayed, relay_fresh_seconds)
        app, ambiguous, stale = seen["app"], seen["ambiguous"], seen["stale"]
        declared = binding_data.get("image")
        observed = seen["observed"]
        source = binding_data.get("source")
        path = source.split("#", 1)[0] if isinstance(source, str) else ""
        policy = extension.get("releasePolicy") or {}
        product = policy.get("ltsProduct") if isinstance(policy, dict) else None
        if not isinstance(product, str) or not _PRODUCT.fullmatch(product):
            product = None
        state = "unknown" if ambiguous or not seen["present"] else _catalog_comparison(declared, observed, stale)
        lts_result = (
            "unknown"
            if ambiguous or not seen["present"]
            else _lts_comparison(
                observed,
                lts.get(product) if product else None,
                stale,
            )
        )
        lifecycle = lts.get(product) if product else None
        desired_image, observed_image = _image(declared), _image(observed)
        same_repository = bool(desired_image and observed_image and desired_image[0] == observed_image[0])
        today = datetime.now(timezone.utc).date()
        catalog_support = support_state(desired_image[1] if desired_image else "", lifecycle, today=today)
        runtime_support = support_state(observed_image[1] if observed_image and same_repository else "", lifecycle, today=today, stale=stale)
        catalog_lts = _lts_comparison(declared, lifecycle, False)
        upgrade_action = _lts_upgrade_action(declared, observed, catalog_lts, lts_result)
        candidates = prs_by_file.get(path, [])
        repo = (_image(declared) or _image(observed) or ("", "", ""))[0]
        exact = [pr for pr in candidates if repo and repo in cast(set[str], pr["imageRepos"])]
        possible = [pr for pr in candidates if not pr["patchKnown"] or not repo]
        declared_repo = (_image(declared) or ("", "", ""))[0]
        compose_source = re.fullmatch(r"apps/[a-z0-9_-]+/compose\.ya?ml", path)
        renovate = "pending" if exact else "unknown" if possible or not complete or not declared_repo or not compose_source else "none"
        # Link only to a PR with image evidence, not another service in one Compose.
        links = sorted({str(pr["url"]) for pr in exact})[:3]
        services.append(
            {
                "entityRef": ref,
                "serviceId": ref.split("/", 1)[1],
                "name": str(
                    (entity.get("metadata") or {}).get("title") or (entity.get("metadata") or {}).get("name") or ref,
                ),
                "catalogSource": path,
                "runtimeProvider": binding.provider,
                "appState": app.state if app is not None else None,
                "declaredImage": (declared if isinstance(declared, str) and _image(declared) else None),
                "observedImage": observed if _image(observed) else None,
                # Provenance de la version observée : "truenas" (lecture directe) ou "relay" (signé).
                "observedSource": seen["source"] if _image(observed) else None,
                "observedAgeSeconds": seen["age"],
                "catalogVersionState": state,
                "ltsVersion": ((lts[product] or {}).get("version") if product and product in lts else None),
                "ltsState": lts_result,
                "catalogLtsState": catalog_lts,
                "catalogSupportState": catalog_support,
                "runtimeSupportState": runtime_support,
                "ltsPolicyState": lts_policy_state(lifecycle),
                "lifecycleGeneratedAt": (lifecycle or {}).get("generatedAt"),
                "ltsUpgradeAction": upgrade_action,
                "ltsSource": f"{_EOL}/{product}/" if product else None,
                "renovateState": renovate,
                "renovatePrs": links,
            },
        )
    counts = Counter(item["catalogVersionState"] for item in services)
    lts_counts = Counter(item["ltsState"] for item in services)
    renovate_counts = Counter(item["renovateState"] for item in services)
    upgrade_counts = Counter(item["ltsUpgradeAction"] for item in services)
    return {
        "schemaVersion": 1,
        "model": "homelab-service-version-drift",
        "catalogRevision": catalog.get("catalogRevision"),
        "observedAt": runtime.observed_at,
        "runtimeStale": runtime.stale,
        "renovateEvidenceComplete": complete,
        "renovateScanState": renovate_scan_state,
        "summary": {
            "services": len(services),
            "catalogDrift": counts["drift"],
            "catalogUnknown": counts["unknown"] + counts["stale"],
            "ltsBehind": lts_counts["behind"],
            "runtimeEol": sum(item["runtimeSupportState"] == "eol" for item in services),
            "catalogEol": sum(item["catalogSupportState"] == "eol" for item in services),
            "supportUnknown": sum(item["runtimeSupportState"] in {"unknown", "stale"} for item in services),
            "ltsMissingUpgrades": upgrade_counts["catalog_update_review"] + upgrade_counts["deployment_update_review"],
            "ltsBranchReview": upgrade_counts["branch_review"],
            "ltsUpgradeUnknown": upgrade_counts["unknown"],
            "ltsUnknown": lts_counts["unknown"] + lts_counts["stale"],
            "renovatePending": renovate_counts["pending"],
            "renovateOpenPrCount": open_pr_count,
            "renovateUnknown": renovate_counts["unknown"],
            "observedViaRelay": sum(item["observedSource"] == "relay" for item in services),
        },
        "services": sorted(services, key=lambda row: row["entityRef"]),
    }


async def _bounded_truenas_runtime() -> TrueNASRuntimeSnapshot:
    """Lecture runtime bornée ; la lecture en cours continue et remplit le cache partagé."""
    try:
        return await asyncio.wait_for(fetch_truenas_runtime(), timeout=_RUNTIME_WAIT_SECONDS)
    except TimeoutError:
        return TrueNASRuntimeSnapshot(
            observed_at=utc_now(),
            configured=True,
            reachable=False,
            error=f"TrueNAS runtime read exceeded {_RUNTIME_WAIT_SECONDS:g}s",
        )


async def build_service_version_report(
    relay_reader: Callable[[Any], Awaitable[dict[str, tuple[str, int]]]] | None = None,
    relay_fresh_seconds: int = 900,
) -> dict[str, Any]:
    """No unauthenticated route may invoke this private multi-provider reader.

    ``relay_reader`` est injecté par la route : le Relay importe déjà ce module
    (producteur des images), l'importer ici créerait un cycle.
    """
    catalog = await fetch_catalog_v2_source()
    products = {
        str((entity.get("x-nabla") or {}).get("releasePolicy", {}).get("ltsProduct"))
        for entity in catalog.get("entities", [])
        if isinstance(entity, dict) and isinstance((entity.get("x-nabla") or {}).get("releasePolicy"), dict)
    }
    products = {p for p in products if _PRODUCT.fullmatch(p)}
    runtime, sources = await asyncio.gather(_bounded_truenas_runtime(), _fetch_sources(products))
    # Cloud ne joint pas TrueNAS : seule la version signée par le Relay peut y être observée.
    relayed = await relay_reader(catalog.get("catalogRevision")) if relay_reader and not runtime.reachable else {}
    return project_version_report(
        catalog,
        runtime,
        renovate_prs=sources["prs"],
        renovate_complete=sources["complete"],
        renovate_scan_state=sources["scan_state"],
        lts=sources["lts"],
        relayed=relayed,
        relay_fresh_seconds=relay_fresh_seconds,
    )
