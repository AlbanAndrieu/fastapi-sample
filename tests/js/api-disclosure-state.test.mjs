import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";
import { createDisclosureState } from "../../nabla/api/assets/api-disclosure-state.js";
import { serviceTelemetry } from "../../nabla/api/assets/api-service-telemetry.js";

test("a manual close overrides changing evidence defaults, including absent groups", () => {
  const state = createDisclosureState();
  assert.equal(state.resolve("core-critical", true), true);
  state.remember("core-critical", { open: false });
  state.remember("support", { open: true });
  state.remember("core-critical", null);
  assert.equal(state.resolve("core-critical", true), false);
  assert.equal(state.resolve("support", false), true);
  state.remember("core-critical", { open: true });
  assert.equal(state.resolve("core-critical", false), true);
  assert.equal(state.resolve("new", false), false);
});

test("reapplying filters leaves manually closed matching groups closed", () => {
  const source = readFileSync(
    new URL("../../nabla/api/assets/api-service-filter.js", import.meta.url),
    "utf8",
  );
  const group = {
    dataset: { serviceGroup: "core-critical" },
    hidden: false,
    open: false,
    querySelectorAll: () => [{ hidden: false }],
  };
  const { updateGroupVisibility, filters } = runInNewContext(
    source.replace(/^export /gm, "") + "\n({ updateGroupVisibility, filters })",
    { document: { querySelectorAll: () => [group] } },
  );
  filters.query = "keycloak";
  updateGroupVisibility();
  assert.equal(group.open, true);
  group.open = false;
  updateGroupVisibility();
  assert.equal(group.open, false);
  filters.query = "prometheus";
  updateGroupVisibility();
  assert.equal(group.open, true);
});

test("Keycloak native scrape distinguishes missing, UP and DOWN from Prometheus itself", () => {
  const row = { dataset: { serviceKey: "albandrieu_keycloak" } };
  const snapshot = {
    homelab: {
      telemetry_catalogue: {
        keycloak: {
          gatusMonitorIds: ["keycloak-ready"],
          prometheusJobs: ["keycloak"],
        },
      },
    },
    platform_metrics: {
      generated_at: new Date().toISOString(),
      metrics: { prometheus_up: { value: 1 } },
      exporter_jobs: {},
    },
  };
  assert.equal(serviceTelemetry(snapshot, row).exporter.status, "unknown");
  snapshot.platform_metrics.exporter_jobs.keycloak = 1;
  assert.equal(serviceTelemetry(snapshot, row).exporter.status, "up");
  snapshot.platform_metrics.exporter_jobs.keycloak = 0;
  const result = serviceTelemetry(snapshot, row);
  assert.equal(result.prometheus.status, "up");
  assert.equal(result.exporter.status, "down");
  assert.equal(result.gatus.status, "unavailable");
});

test("catalogue declares capability separately from observed scrape status", () => {
  const snapshot = {
    homelab: {
      telemetry_catalogue: {
        "new-service": {
          gatusMonitorIds: [],
          prometheusJobs: ["dynamic_job", "other_job"],
        },
        "no-telemetry": { gatusMonitorIds: [], prometheusJobs: [] },
      },
    },
    platform_metrics: {
      generated_at: new Date().toISOString(),
      exporter_jobs: { dynamic_job: 1 },
    },
  };
  const row = { dataset: { topologyId: "new-service" } };
  assert.equal(serviceTelemetry(snapshot, row).exporter.status, "unknown");
  assert.equal(serviceTelemetry(snapshot, row).gatus.status, "not_configured");
  snapshot.platform_metrics.exporter_jobs.other_job = 0;
  assert.equal(serviceTelemetry(snapshot, row).exporter.status, "down");
  snapshot.platform_metrics.exporter_jobs.other_job = 1;
  assert.equal(serviceTelemetry(snapshot, row).exporter.status, "up");
  snapshot.platform_metrics.generated_at = "2020-01-01T00:00:00Z";
  assert.equal(serviceTelemetry(snapshot, row).exporter.status, "unknown");
  const noTelemetry = serviceTelemetry(snapshot, {
    dataset: { topologyId: "no-telemetry" },
  });
  assert.equal(noTelemetry.exporter, null);
  assert.equal(noTelemetry.prometheus, null);
});
