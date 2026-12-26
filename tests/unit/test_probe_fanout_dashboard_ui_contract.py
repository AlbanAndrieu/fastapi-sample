"""Static contracts for the live homelab probe fan-out dashboard."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = ROOT / "nabla" / "api" / "assets" / "api-probe-fanout-dashboard.js"
SHARED = ROOT / "nabla" / "api" / "assets" / "api-homelab-health.js"
BOOTSTRAP = ROOT / "nabla" / "api" / "assets" / "api-health.js"
STYLES = ROOT / "nabla" / "api" / "assets" / "api.css"


def test_probe_dashboard_reuses_existing_probe_fetch_events() -> None:
    shared = SHARED.read_text(encoding="utf-8")
    bootstrap = BOOTSTRAP.read_text(encoding="utf-8")

    assert '"homelab-probes:update"' in shared
    assert '"homelab-probes:loading"' in shared
    assert '"homelab-probes:error"' in shared
    assert "installProbeFanoutDashboard" in bootstrap
    assert 'fetchHomelabProbeMatrix({ reason: "manual" })' in DASHBOARD.read_text(
        encoding="utf-8",
    )


def test_probe_dashboard_separates_latest_and_retained_evidence() -> None:
    javascript = DASHBOARD.read_text(encoding="utf-8")

    assert 'row?.probe_source === "origin"' in javascript
    assert 'row?.probe_source === "deadline"' in javascript
    assert 'row?.probe_source === "memory"' in javascript
    assert "Latest rotating wave" in javascript
    assert "Retained previous evidence" in javascript
    assert "probe_observed_at" in javascript  # display UTC observation timestamp
    assert "probe_age_seconds" in javascript
    assert "probe_interval_seconds" in javascript
    assert "next_probe_in_seconds" in javascript


def test_probe_dashboard_exposes_coverage_health_and_runtime_warmup() -> None:
    javascript = DASHBOARD.read_text(encoding="utf-8")

    assert "evidence coverage" in javascript
    assert "healthy coverage" in javascript
    assert "Evidence warm-up" in javascript
    assert "probe_runtime" in javascript
    assert "probe worker uptime" in javascript
    assert "minimum full rotation" in javascript
    assert "Excluded from coverage denominator" in javascript
    assert "eligible probe slots" in javascript
    assert "probe-coverage-segment--${kind}" in javascript
    assert 'progressSegment(counts.ok, eligible, "ok"' in javascript
    assert 'progressSegment(counts.fail, eligible, "fail"' in javascript
    assert "const { counts, eligible, gap } = model;" in javascript
    assert "`${gap.unobserved} not yet observed`" in javascript


def test_probe_dashboard_keeps_targets_and_states_in_separate_cells() -> None:
    javascript = DASHBOARD.read_text(encoding="utf-8")

    assert "probe-dashboard-target" in javascript
    assert "probe-state-badge" in javascript
    assert 'target="_blank" rel="noopener noreferrer"' in javascript
    assert "rowDetail(row)" in javascript
    assert "service probe fan-out budget exceeded" not in javascript


def test_probe_dashboard_clarifies_runtime_timeout_when_raw_api_is_healthy() -> None:
    javascript = DASHBOARD.read_text(encoding="utf-8")

    assert "TrueNAS runtime: Call timeout" in javascript
    assert "the raw TrueNAS API probe is healthy" in javascript
    assert "does not mark the platform down" in javascript


def test_probe_dashboard_styles_are_loaded() -> None:
    styles = STYLES.read_text(encoding="utf-8")

    assert '@import url("./api-probe-fanout-dashboard.css");' in styles


def test_probe_dashboard_exposes_operator_triage_without_new_fanout() -> None:
    javascript = DASHBOARD.read_text(encoding="utf-8")

    assert "Problems only" in javascript
    assert "All scopes" in javascript
    assert "Copy diagnostics" in javascript
    assert "matchesOperatorFilter" in javascript
    assert "captureStateChanges" in javascript
    assert "errorCategory" in javascript
    assert 'state !== "ok" && (row?.http_status || kind.includes("http"))' in javascript
    assert "freshness ${(age / interval).toFixed(1)}x cadence" in javascript
    assert "phase 4/4 · rolling evidence ready" in javascript
    assert "sanitizedDiagnostics" in javascript
    assert 'fetchHomelabProbeMatrix({ reason: "manual" })' in javascript
    assert "fetch(" not in javascript


def test_probe_dashboard_treats_protected_matrix_as_auth_flow() -> None:
    shared = (Path(__file__).parents[2] / "nabla" / "api" / "assets" / "api-homelab-health.js").read_text(encoding="utf-8")
    dashboard = DASHBOARD.read_text(encoding="utf-8")

    assert '"X-Diagnostics-Key"' in shared
    assert '"diagnostics_auth_required"' in shared
    assert "Raw probe matrix access denied by the server" in shared
    assert "response.status === 401 || response.status === 403" in shared
    assert '"probe_matrix_unavailable"' in shared
    assert 'probe_snapshot_source: "health-board"' in shared
    assert "window.prompt" in dashboard
    assert "aggregate probe health remains visible" in dashboard
    assert "Raw probe matrix is not available on this deployment" in dashboard


def test_probe_dashboard_identifies_protected_access_and_missing_slots() -> None:
    javascript = DASHBOARD.read_text(encoding="utf-8")
    assert 'row?.cloudflare_service_token_rejected === true' in javascript
    assert '"AUTH_FAILED"' in javascript
    assert '"ACCESS_PROTECTED"' in javascript
    assert '"ORIGIN_UNVERIFIED"' in javascript
    assert '"TIMEOUT"' in javascript
    assert '"NO_EVIDENCE"' in javascript
    assert 'unobserved_slots' in javascript
    assert "Eligible without evidence" in javascript
    assert "not deadlines" in javascript


def test_probe_dashboard_disambiguates_rotation_absence_and_worker_uptime() -> None:
    javascript = DASHBOARD.read_text(encoding="utf-8")
    assert "counts may overlap" in javascript
    assert "excluded from denominator" in javascript
    assert "not worker age" in javascript
    assert 'if (row?.probe_source === "unobserved") return "not_executed";' in javascript
    assert "Not executed / no retained evidence" in javascript
    assert 'operatorFilter.state === "unknown" && state === "not_executed"' in javascript
