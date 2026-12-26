import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { runInNewContext } from "node:vm";
import { createDisclosureState } from "../../nabla/api/assets/api-disclosure-state.js";

const source = readFileSync(
  fileURLToPath(
    new URL(
      "../../nabla/api/assets/api-probe-fanout-dashboard.js",
      import.meta.url,
    ),
  ),
  "utf8",
);
// Les imports ESM sont retirés : seules les fonctions pures de classement sont testées.
const { classifyKnownRows, stateClass, matchesOperatorFilter, operatorFilter } =
  runInNewContext(
    `${source.replace(/^import[\s\S]*?;\n/gm, "").replace(/^export /gm, "")}\n({ classifyKnownRows, stateClass, matchesOperatorFilter, operatorFilter })`,
    { createDisclosureState },
  );

const disabled = {
  id: "langfuse-web",
  probe_scope: "public",
  probe_source: "origin",
  state: "fail",
  lifecycle: "disabled",
  not_deployed: true,
};
const activeOutage = {
  id: "reactive-resume",
  probe_scope: "LAN",
  probe_source: "origin",
  state: "fail",
};

test("planned/disabled failure is expected, not red", () => {
  assert.equal(stateClass(disabled), "expected");
  const counts = classifyKnownRows([disabled]);
  assert.equal(counts.expected, 1);
  assert.equal(counts.fail, 0);
});

test("a real outage of an active service stays failed", () => {
  assert.equal(stateClass(activeOutage), "fail");
  const counts = classifyKnownRows([disabled, activeOutage]);
  assert.equal(counts.fail, 1);
  assert.equal(counts.expected, 1);
});

test("problems filter hides expected failures but keeps real ones", () => {
  operatorFilter.state = "problems";
  try {
    assert.equal(matchesOperatorFilter(disabled), false);
    assert.equal(matchesOperatorFilter(activeOutage), true);
  } finally {
    operatorFilter.state = "all";
  }
});

test("legend and filter name the expected state", () => {
  assert.ok(source.includes("◆ expected · not active"));
  assert.ok(source.includes('<option value="expected">'));
});

const { relayRows } = runInNewContext(
  `${source.replace(/^import[\s\S]*?;\n/gm, "").replace(/^export /gm, "")}\n({ relayRows })`,
  { createDisclosureState },
);

test("a real outage seen by the Relay stays red with its provenance", () => {
  const [row] = relayRows({
    enabled: true,
    services: [
      { id: "reactive-resume", state: "fail", age_seconds: 120, stale: false },
    ],
  });
  assert.equal(row.probe_source, "relay");
  assert.equal(stateClass(row), "fail");
});

test("stale or ageless Relay evidence never turns green", () => {
  const rows = relayRows({
    enabled: true,
    services: [
      { id: "old", state: "ok", age_seconds: 4000, stale: true },
      { id: "ageless", state: "ok" },
      { id: "fresh", state: "ok", age_seconds: 60, stale: false },
      { id: "off", state: "inactive", age_seconds: 60, stale: false },
    ],
  });
  const byId = Object.fromEntries(rows.map((row) => [row.id, stateClass(row)]));
  assert.equal(byId.old, "warn");
  assert.equal(byId.ageless, "warn");
  assert.equal(byId.fresh, "ok");
  assert.equal(byId.off, "expected");
  // Les verdicts relayés ne gonflent jamais la couverture de cet observateur.
  assert.equal(classifyKnownRows(rows).ok, 0);
});

test("signed Relay details explain the verdict without changing it", () => {
  const rows = relayRows({
    enabled: true,
    services: [
      // Détails « sains » sur une preuve périmée : jamais verte.
      {
        id: "old",
        state: "ok",
        age_seconds: 4000,
        stale: true,
        http: 200,
        direct: "ok",
      },
      // Vraie panne avec un conteneur qui tourne : reste rouge.
      {
        id: "down",
        state: "fail",
        age_seconds: 60,
        stale: false,
        http: 502,
        ms: 87,
        runtime: "RUNNING",
        lan: "ok",
        tls: false,
      },
      {
        id: "planned",
        state: "fail",
        age_seconds: 60,
        stale: false,
        lifecycle: "planned",
      },
      {
        id: "planned-up",
        state: "ok",
        age_seconds: 60,
        stale: false,
        lifecycle: "planned",
      },
    ],
  });
  const byId = Object.fromEntries(rows.map((row) => [row.id, row]));
  assert.equal(stateClass(byId.old), "warn");
  assert.equal(stateClass(byId.down), "fail");
  assert.equal(byId.down.http_status, 502);
  assert.equal(byId.down.latency_ms, 87);
  assert.equal(
    byId.down.relay_detail,
    "LAN ok · container RUNNING · TLS untrusted",
  );
  assert.equal(stateClass(byId.planned), "expected");
  assert.equal(stateClass(byId["planned-up"]), "ok");
});

test("Relay provenance is labelled in the fan-out and the LAN/TCP card", () => {
  assert.ok(source.includes('"via Relay"'));
  assert.ok(source.includes("relayNote(lastRelay)"));
});

const { coverageGap, progressModel } = runInNewContext(
  `${source.replace(/^import[\s\S]*?;\n/gm, "").replace(/^export /gm, "")}\n({ coverageGap, progressModel })`,
  {
    createDisclosureState,
    sanitizedPhaseTiming: () => null,
    sanitizedDeadlinePhaseCounts: () => null,
  },
);

test("94% coverage has six mutually exclusive missing slots, not nine", () => {
  const rows = [
    { id: "old", probe_source: "memory", probe_stale: true },
    { id: "slow", probe_source: "deadline" },
    { id: "new", probe_source: "unobserved" },
    { id: "ok", probe_source: "origin", state: "ok" },
  ];
  const gap = coverageGap(rows, 6);
  assert.equal(gap.stale, 1);
  assert.equal(gap.deadline, 1);
  assert.equal(gap.unobserved, 4);
  assert.equal(gap.rows.length, 3);
  assert.equal(gap.stale + gap.deadline + gap.unobserved, 6);
  const model = progressModel({
    probe_summary: { public: { eligible: 100, evidence: { known: 94 } } },
  });
  assert.equal(model.coverage, 94);
  assert.equal(model.unknown, 6);
});
