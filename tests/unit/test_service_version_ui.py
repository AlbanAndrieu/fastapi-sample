"""Security and UI wiring for the H05 service-version evidence feed."""

from pathlib import Path

from nabla.route_policy import Credential, Visibility, route_policy_for

ROOT = Path(__file__).resolve().parents[2]


def test_version_endpoint_is_owner_only_and_not_public() -> None:
    policy = route_policy_for("/api/homelab/versions")
    assert policy.visibility is Visibility.OWNER
    assert policy.credential is Credential.DIAGNOSTICS_KEY
    routes = (ROOT / "nabla/api/health_routes.py").read_text(encoding="utf-8")
    assert '"/api/homelab/versions"' in routes
    assert "build_service_version_report(" in routes
    assert "relay_reader=public_status_relay.relayed_images" in routes
    # Le Relay importe le rapport de versions (producteur) : l'inverse recréerait un cycle d'import.
    drift = (ROOT / "nabla/api/service_version_drift.py").read_text(encoding="utf-8")
    assert "public_status_relay" not in drift
    assert "response.headers.update(_PRIVATE_NO_STORE_HEADERS)" in routes
    public = (ROOT / "nabla/api/ui_public_services.py").read_text(encoding="utf-8")
    assert "versionDrift" not in public
    assert "renovatePrs" not in public


def test_owner_only_js_does_not_run_on_public_directory() -> None:
    module = (ROOT / "nabla/api/assets/api-health.js").read_text(encoding="utf-8")
    entry = (ROOT / "nabla/api/assets/api-health-entry.js").read_text(encoding="utf-8")
    widget = (ROOT / "nabla/api/assets/api-service-version-evidence.js").read_text(
        encoding="utf-8",
    )
    owner = (ROOT / "nabla/api/assets/api-owner-evidence-overviews.js").read_text(
        encoding="utf-8",
    )
    assert "if (authenticated) installOwnerEvidenceOverviews();" in module
    assert "installServiceVersionOverview();" in owner
    assert "installCryptoEvidenceOverview();" in owner
    assert "api-owner-evidence-overviews" not in entry
    assert '"/api/homelab/versions"' in widget
    assert '"same-origin"' in widget
    assert "textContent" in widget
    assert "new URLSearchParams" not in widget
    assert "api-service-version-evidence" not in entry
    assert "No confirmed drift or Renovate PR" in widget
    assert "Unknown is not compliant" in widget


def test_renovate_pr_url_is_scoped_to_approved_repo() -> None:
    widget = (ROOT / "nabla/api/assets/api-service-version-evidence.js").read_text(
        encoding="utf-8",
    )
    assert "AlbanAndrieu" in widget
    assert "nabla-compose" in widget
    assert 'link.rel = "noopener noreferrer"' in widget
    assert "innerHTML" not in widget


def test_lts_upgrade_review_is_visible_without_anonymous_exposure() -> None:
    widget = (ROOT / "nabla/api/assets/api-service-version-evidence.js").read_text(
        encoding="utf-8",
    )
    assert "ltsUpgradeAction" in widget
    assert "ltsMissingUpgrades" in widget
    assert "LTS upgrades to review" in widget
    assert "innerHTML" not in widget
