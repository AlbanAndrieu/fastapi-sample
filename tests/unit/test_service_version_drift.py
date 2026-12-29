"""H05 versions: revision-specific catalog, explicit LTS, and Renovate evidence."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import httpx

from nabla.api.homelab_runtime_models import TrueNASRuntimeSnapshot, observed_app
from nabla.api.service_version_drift import (
    _catalog_comparison,
    _fetch_renovate_scan_state,
    _image,
    _image_repos_in_patch,
    _latest_lts,
    _lts_comparison,
    _lts_upgrade_action,
    _renovate_candidates,
    _renovate_login,
    observed_images,
    project_version_report,
)


def catalog(declared: str | None = None, product: str | None = None) -> dict:
    runtime = {
        "provider": "truenas-app",
        "appId": "grafana",
        "containerService": "loki",
        "source": "apps/grafana/compose.yml#services/loki",
    }
    if declared is not None:
        runtime["image"] = declared
    extension = {"runtime": runtime}
    if product:
        extension["releasePolicy"] = {"ltsProduct": product}
    return {
        "catalogRevision": "sha256:" + "a" * 64,
        "entities": [
            {
                "kind": "Resource",
                "entityRef": "resource:default/loki",
                "metadata": {"name": "loki", "title": "Loki"},
                "x-nabla": extension,
            },
        ],
    }


def runtime(
    image: str | None = "grafana/loki:3.7.11",
    *,
    stale: bool = False,
) -> TrueNASRuntimeSnapshot:
    details = [{"service_name": "loki", "image": image}] if image else []
    return TrueNASRuntimeSnapshot(
        observed_at="2026-12-05T20:00:00Z",
        configured=True,
        reachable=True,
        stale=stale,
        apps=[
            observed_app(
                {
                    "id": "grafana",
                    "name": "grafana",
                    "state": "RUNNING",
                    "active_workloads": {"container_details": details},
                },
            ),
        ],
    )


def test_drift_exact_tag_and_compose_default() -> None:
    variable = "prom/prometheus:" + "$" + "{PROMETHEUS_IMG:-v3.16.0}"
    assert _image(variable) == ("prom/prometheus", "v3.16.0", "")
    assert _catalog_comparison("grafana/loki:3.7.11", "grafana/loki:3.7.11", False) == "match"
    assert _catalog_comparison("grafana/loki:3.7.11", "grafana/loki:3.7.6", False) == "drift"
    assert _catalog_comparison("grafana/loki:3.7.11", "example/loki:3.7.11", False) == "drift"


def test_drift_pinned_compose_defaults() -> None:
    digest = "sha256:" + "a" * 64
    whole = "$" + "{NETBOX_IMAGE:-docker.io/netboxcommunity/netbox:v4.3.2@" + digest + "}"
    assert _image(whole) == ("netboxcommunity/netbox", "v4.3.2", digest)
    tag_only = "prom/prometheus:" + "$" + "{PROMETHEUS_IMG:-v3.16.0@" + digest + "}"
    assert _image(tag_only) == ("prom/prometheus", "v3.16.0", digest)
    # Un défaut flottant reste inconnu ; un défaut imbriqué n'est pas résolu.
    assert _image("$" + "{NEO4J_IMAGE:-neo4j:latest}") is None
    assert _image("$" + "{A:-" + "$" + "{B:-neo4j:5}}") is None


def test_floating_tags_are_not_version_evidence() -> None:
    assert _image("ghcr.io/llm/litellm:main-stable") is None
    assert _catalog_comparison("redis:latest", "redis:latest", False) == "unknown"
    assert _catalog_comparison("docker.io/library/redis:8.4", "redis:8.4", False) == "match"


def test_unresolved_variables_digest_and_stale_fail_closed() -> None:
    assert (
        _catalog_comparison(
            "grafana/loki:" + "$" + "{TAG}",
            "grafana/loki:3.7.11",
            False,
        )
        == "unknown"
    )
    assert (
        _catalog_comparison(
            "grafana/loki:3.7.11",
            "grafana/loki@sha256:" + "a" * 64,
            False,
        )
        == "unknown"
    )
    assert _catalog_comparison("grafana/loki:3.7.11", "grafana/loki:3.7.6", True) == "stale"
    assert _image("http://169.254.169.254/latest/meta-data") is None


def test_lts_requires_real_vendor_policy_and_supported_cycle() -> None:
    data = {
        "result": {
            "releases": [
                {"isLts": False, "latest": {"name": "99.0.0"}},
                {
                    "isLts": True,
                    "isMaintained": True,
                    "isEol": False,
                    "latest": {"name": "3.7.11"},
                },
                {"isLts": True, "isEol": True, "latest": {"name": "4.0.0"}},
            ],
        },
    }
    assert _latest_lts(data) == {"available": True, "version": "3.7.11"}
    reference = {"available": True, "version": "3.7.11"}
    assert _lts_comparison("grafana/loki:3.7.6", reference, False) == "behind"
    assert _lts_comparison("grafana/loki:4.0.0", reference, False) == "different"
    assert _lts_comparison("grafana/loki:3.7.11", reference, False) == "current"
    assert _lts_comparison("grafana/loki:3.7.11", None, False) == "unknown"
    assert _latest_lts(
        {"result": {"releases": [{"isLts": False}]}},
    ) == {"available": False}


def test_renovate_requires_bot_and_exact_image_patch() -> None:
    assert _renovate_login("renovate[bot]")
    assert _renovate_login("nabla-compose-renovate[bot]")
    assert not _renovate_login("human-renovate")
    assert not _renovate_login("renovate-human[bot]")
    prs = [
        {
            "url": "https://github.com/AlbanAndrieu/nabla-compose/pull/123",
            "files": [
                {
                    "filename": "apps/grafana/compose.yml",
                    "patch": ("@@ -1,2 +1,2 @@\n- image: grafana/loki:3.7.6\n+ image: grafana/loki:3.7.11"),
                },
            ],
        },
    ]
    found, complete = _renovate_candidates(prs, complete=True)
    assert complete
    assert "grafana/loki" in found["apps/grafana/compose.yml"][0]["imageRepos"]


def test_renovate_matches_quoted_and_normalized_image_repositories() -> None:
    """Une image YAML citée ou Docker Hub explicite ne masque pas une PR."""
    for image in (
        '"grafana/loki:3.7.12"',
        "'grafana/loki:3.7.12'",
        "docker.io/grafana/loki:3.7.12",
        '"docker.io/grafana/loki:3.7.12"',
    ):
        url = "https://github.com/AlbanAndrieu/nabla-compose/pull/123"
        report = project_version_report(
            catalog("grafana/loki:3.7.11"),
            runtime(),
            renovate_prs=[
                {
                    "url": url,
                    "files": [
                        {
                            "filename": "apps/grafana/compose.yml",
                            "patch": f"+    image: {image}",
                        },
                    ],
                },
            ],
            renovate_complete=True,
            renovate_scan_state="success",
            lts={},
        )
        row = report["services"][0]
        assert row["renovateState"] == "pending", image
        assert row["renovatePrs"] == [url]


def test_renovate_image_patch_ignores_comments_and_other_fields() -> None:
    """Un texte contenant image: ne constitue pas une déclaration Compose."""
    patch = "\n".join(
        [
            "+ # image: grafana/loki:3.7.12",
            "+ description: image: grafana/loki:3.7.12",
            "  image: grafana/loki:3.7.12",
            '+ image: "docker.io/library/redis:8.4"',
            "+ image: grafana/loki:latest",
            "+ image: example/loki:3.7.12",
        ],
    )
    assert _image_repos_in_patch(patch) == {"redis", "grafana/loki", "example/loki"}


def test_projection_reports_drift_lts_and_renovate_pr() -> None:
    prs = [
        {
            "url": "https://github.com/AlbanAndrieu/nabla-compose/pull/123",
            "files": [
                {
                    "filename": "apps/grafana/compose.yml",
                    "patch": ("- image: grafana/loki:3.7.11\n+ image: grafana/loki:3.7.12"),
                },
            ],
        },
    ]
    report = project_version_report(
        catalog("grafana/loki:3.7.12", "loki"),
        runtime(),
        renovate_prs=prs,
        renovate_complete=True,
        renovate_scan_state="success",
        lts={"loki": {"available": True, "version": "3.7.12"}},
    )
    row = report["services"][0]
    assert row["entityRef"] == "resource:default/loki"
    assert row["catalogVersionState"] == "drift"
    assert row["ltsState"] == "behind"
    assert row["renovateState"] == "pending"
    assert row["renovatePrs"] == [
        "https://github.com/AlbanAndrieu/nabla-compose/pull/123",
    ]
    assert report["summary"]["catalogDrift"] == 1
    assert report["summary"]["renovatePending"] == 1


def test_missing_image_or_lts_is_unknown_not_current() -> None:
    row = project_version_report(
        catalog(),
        runtime(),
        renovate_prs=[],
        renovate_complete=True,
        renovate_scan_state="success",
        lts={},
    )["services"][0]
    assert row["catalogVersionState"] == "unknown"
    assert row["ltsState"] == "unknown"
    assert row["renovateState"] == "unknown"


def test_stale_true_nas_and_failed_github_fail_closed() -> None:
    row = project_version_report(
        catalog("grafana/loki:3.7.11"),
        runtime(stale=True),
        renovate_prs=None,
        renovate_complete=False,
        lts={},
    )["services"][0]
    assert row["catalogVersionState"] == "stale"
    assert row["renovateState"] == "unknown"


def test_one_compose_file_other_image_is_not_loki_renovate() -> None:
    prs = [
        {
            "url": "https://github.com/AlbanAndrieu/nabla-compose/pull/789",
            "files": [
                {
                    "filename": "apps/grafana/compose.yml",
                    "patch": ("- image: grafana/mimir:1.0.0\n+ image: grafana/mimir:1.0.1"),
                },
            ],
        },
    ]
    row = project_version_report(
        catalog("grafana/loki:3.7.11"),
        runtime(),
        renovate_prs=prs,
        renovate_complete=True,
        renovate_scan_state="success",
        lts={},
    )["services"][0]
    assert row["renovateState"] == "none"
    assert row["renovatePrs"] == []


def test_lts_upgrade_action_distinguishes_catalog_and_deployment() -> None:
    assert _lts_upgrade_action("redis:7.2.1", "redis:7.2.0", "behind", "behind") == "catalog_update_review"
    assert _lts_upgrade_action("redis:7.2.2", "redis:7.2.1", "current", "behind") == "deployment_update_review"
    assert _lts_upgrade_action("redis:7.2.2", "redis:8.0.0", "current", "different") == "branch_review"
    assert _lts_upgrade_action("redis:7.2.2", "redis:7.2.1", "current", "stale") == "unknown"
    assert _lts_upgrade_action("redis:7.2.2", "other:7.2.1", "current", "behind") == "unknown"
    assert _lts_upgrade_action(None, "redis:7.2.1", "unknown", "behind") == "unknown"


def test_invalid_or_unverified_lts_feed_is_not_no_lts() -> None:
    for release in (
        {"latest": {"name": "7.2.2"}},
        {"isLts": True, "latest": {"name": "7.2.2"}},
        {"isLts": True, "isMaintained": True, "isEol": False, "latest": {}},
    ):
        assert _latest_lts({"result": {"releases": [release]}}) is None


def test_projection_reports_missing_deployment_upgrade_without_renovate_pr() -> None:
    report = project_version_report(
        catalog("grafana/loki:3.7.12", "loki"),
        runtime(),
        renovate_prs=[],
        renovate_complete=True,
        renovate_scan_state="success",
        lts={"loki": {"available": True, "version": "3.7.12"}},
    )
    row = report["services"][0]
    assert row["catalogLtsState"] == "current"
    assert row["ltsUpgradeAction"] == "deployment_update_review"
    assert report["summary"]["ltsMissingUpgrades"] == 1
    assert row["renovateState"] == "none"


def test_empty_pr_list_without_successful_scan_is_unknown() -> None:
    report = project_version_report(
        catalog("grafana/loki:3.7.11"),
        runtime(),
        renovate_prs=[],
        renovate_complete=True,
        lts={},
    )
    assert report["renovateScanState"] == "unknown"
    assert not report["renovateEvidenceComplete"]
    assert report["services"][0]["renovateState"] == "unknown"


def test_renovate_scan_checks_latest_attempt_and_not_just_green_workflow() -> None:
    now = datetime.now(timezone.utc)
    run = {
        "id": 123,
        "run_attempt": 2,
        "head_branch": "master",
        "event": "schedule",
        "created_at": now.isoformat(),
        "status": "completed",
        "conclusion": "success",
    }
    steps = [{"name": name, "status": "completed", "conclusion": "success"} for name in ("Require Renovate App credentials", "Create GitHub App token", "Renovate")]

    async def probe() -> str:
        def respond(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/actions/workflows/renovate.yml/runs"):
                assert request.url.params["branch"] == "master"
                return httpx.Response(200, json={"workflow_runs": [run]})
            assert request.url.path.endswith("/actions/runs/123/attempts/2/jobs")
            job = {"name": "renovate", "status": "completed", "conclusion": "success", "steps": steps}
            return httpx.Response(200, json={"jobs": [job], "total_count": 1})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            return await _fetch_renovate_scan_state(client, {})

    assert asyncio.run(probe()) == "success"
    steps[-1]["conclusion"] = "skipped"
    assert asyncio.run(probe()) == "skipped"
    steps.pop()
    assert asyncio.run(probe()) == "unknown"
    run["conclusion"] = "failure"
    assert asyncio.run(probe()) == "failed"
    run["created_at"] = (now - timedelta(days=9)).isoformat()
    assert asyncio.run(probe()) == "stale"


def test_projection_reports_eol_separately_from_lts_policy() -> None:
    evidence = {
        "available": False,
        "cycles": [
            {"name": "3.7", "isLts": False, "isEol": True, "isMaintained": False, "latest": {"name": "3.7.11"}},
        ],
        "generatedAt": "2026-12-14T08:00:00Z",
    }
    report = project_version_report(catalog("grafana/loki:3.7.11", "loki"), runtime(), renovate_prs=[], renovate_complete=False, lts={"loki": evidence})
    row = report["services"][0]
    assert row["ltsPolicyState"] == "no_lts_listed"
    assert row["runtimeSupportState"] == "eol"
    assert row["catalogSupportState"] == "eol"
    assert report["summary"]["runtimeEol"] == 1


def unreachable() -> TrueNASRuntimeSnapshot:
    """Cloud : TrueNAS injoignable depuis le WAN."""
    return TrueNASRuntimeSnapshot(observed_at="2026-12-20T20:00:00Z", configured=True, reachable=False)


def _relayed_row(declared: str, relayed: dict[str, tuple[str, int]] | None, runtime_snapshot: TrueNASRuntimeSnapshot | None = None) -> dict:
    return project_version_report(
        catalog(declared, "loki"),
        runtime_snapshot or unreachable(),
        renovate_prs=[],
        renovate_complete=False,
        lts={"loki": {"version": "3.7.11", "available": True}},
        relayed=relayed,
        relay_fresh_seconds=900,
    )["services"][0]


def test_cloud_uses_the_signed_relay_as_observed_version() -> None:
    row = _relayed_row("grafana/loki:3.7.11", {"resource:default/loki": ("grafana/loki:3.7.11", 120)})
    assert (row["catalogVersionState"], row["ltsState"]) == ("match", "current")
    assert (row["observedSource"], row["observedAgeSeconds"]) == ("relay", 120)
    # Déclarée ≠ observée : la colonne catalogue reste celle du catalogue.
    drift = _relayed_row("grafana/loki:3.7.11", {"resource:default/loki": ("grafana/loki:3.6.0", 120)})
    assert (drift["declaredImage"], drift["observedImage"], drift["catalogVersionState"]) == ("grafana/loki:3.7.11", "grafana/loki:3.6.0", "drift")


def test_stale_or_missing_relayed_version_is_never_a_pass() -> None:
    stale = _relayed_row("grafana/loki:3.7.11", {"resource:default/loki": ("grafana/loki:3.7.11", 900)})
    assert (stale["catalogVersionState"], stale["ltsState"], stale["runtimeSupportState"]) == ("stale", "stale", "stale")
    missing = _relayed_row("grafana/loki:3.7.11", {})
    assert (missing["catalogVersionState"], missing["observedSource"], missing["observedImage"]) == ("unknown", None, None)


def test_direct_runtime_wins_over_relay_and_feeds_the_producer() -> None:
    row = _relayed_row("grafana/loki:3.7.11", {"resource:default/loki": ("grafana/loki:3.6.0", 1)}, runtime())
    assert (row["catalogVersionState"], row["observedSource"]) == ("match", "truenas")
    assert observed_images(catalog("grafana/loki:3.7.11"), runtime()) == {"resource:default/loki": "grafana/loki:3.7.11"}
    assert observed_images(catalog("grafana/loki:3.7.11"), runtime(stale=True)) == {}
    assert observed_images(catalog("grafana/loki:3.7.11"), runtime("grafana/loki:latest")) == {}


def test_kubernetes_catalog_version_does_not_inherit_truenas_runtime() -> None:
    data = catalog("quay.io/keycloak/keycloak:26.8.3", "keycloak")
    entity = data["entities"][0]
    entity["x-nabla"]["runtime"].update(provider="kubernetes", namespace="keycloak", workload="keycloak")
    result = project_version_report(
        data,
        runtime(),
        renovate_prs=[],
        renovate_complete=True,
        renovate_scan_state="success",
        lts={"keycloak": {"available": True, "version": "26.8.3"}},
    )
    row = result["services"][0]
    assert row["runtimeProvider"] == "kubernetes"
    assert row["declaredImage"] == "quay.io/keycloak/keycloak:26.8.3"
    assert row["observedImage"] is None
    assert row["catalogLtsState"] == "current"
    assert row["catalogVersionState"] == "unknown"
    assert result["summary"]["renovateOpenPrCount"] == 0
    assert observed_images(data, runtime()) == {}
