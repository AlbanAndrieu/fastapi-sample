import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";
import {
  checkMatchesRow,
  isApiProbe,
} from "../../nabla/api/assets/api-service-diagnostics.js";

const source = readFileSync(
  new URL(
    "../../nabla/api/assets/api-health-ui-probe-grid.js",
    import.meta.url,
  ),
  "utf8",
);
const { retainProbeSlots, observedProbes, probeStateLabel } = runInNewContext(
  `${source.replace(/^export /gm, "")}\n({ retainProbeSlots, observedProbes, probeStateLabel })`,
);

test("missing and partial refreshes always expose the eleven slots in phase order", () => {
  const phases = observedProbes(new Map());
  assert.equal(
    phases.reduce((count, phase) => count + phase[1].length, 0),
    11,
  );
  assert.equal(phases[0][1][0][0], "dns");
  assert.equal(phases[2][1].at(-1)[0], "policy");
  assert.equal(probeStateLabel(undefined), "Not sampled");
});

test("last probe verdict is retained without claiming a fresh pass, then expires", () => {
  const initial = retainProbeSlots(
    null,
    new Map([["tcp", { observed: true, state: "Pass" }]]),
    1000,
  );
  const missing = retainProbeSlots(initial, new Map(), 2000);
  assert.equal(missing.get("tcp").state, "Pass");
  assert.equal(missing.get("tcp").retained, true);
  assert.equal(missing.get("tcp").seenAt, 1000);
  assert.equal(retainProbeSlots(missing, new Map(), 182000).has("tcp"), false);
  const failure = retainProbeSlots(
    missing,
    new Map([["tcp", { observed: true, state: "Failed" }]]),
    3000,
  );
  assert.equal(failure.get("tcp").state, "Failed");
  assert.equal(failure.get("tcp").retained, undefined);
  const disabled = retainProbeSlots(
    failure,
    new Map([["tcp", { disabled: true }]]),
    4000,
  );
  assert.equal(disabled.get("tcp").disabled, true);
});

test("policy survives temporary design-only and missing samples until a new verdict", () => {
  const failed = retainProbeSlots(
    null,
    new Map([["policy", { observed: true, state: "Failed", tone: "fail" }]]),
    1000,
  );
  const pending = retainProbeSlots(
    failed,
    new Map([
      ["policy", { observed: false, state: "Expected", tone: "expected" }],
    ]),
    500000,
  );
  assert.equal(pending.get("policy").tone, "fail");
  assert.equal(pending.get("policy").retained, true);
  const passed = retainProbeSlots(
    pending,
    new Map([["policy", { observed: true, state: "Pass", tone: "ok" }]]),
    500001,
  );
  assert.equal(passed.get("policy").tone, "ok");
  assert.equal(passed.get("policy").retained, undefined);
});

test("API evidence recognizes exact api, versioned and OIDC endpoints, not site roots", () => {
  for (const url of [
    "https://example.com/api",
    "https://example.com/api/v2/status",
    "https://example.com/v1/models",
    "https://example.com/realms/nabla/.well-known/openid-configuration",
  ]) {
    assert.equal(isApiProbe({ observed_probe_url: url }), true);
  }
  assert.equal(isApiProbe({ url: "https://example.com/capacity" }), false);
  assert.equal(isApiProbe({ url: "https://example.com/" }), false);
  assert.equal(isApiProbe({ probe_path: "/api" }), true);
});

test("shared hosts or labels cannot attach another service's exposure evidence", () => {
  const row = {
    dataset: {
      serviceKey: "litellm",
      serviceName: "LiteLLM",
      serviceUrl: "http://172.17.0.24:4000",
    },
  };
  assert.equal(
    checkMatchesRow({ id: "litellm", url: "http://172.17.0.24:4000" }, row),
    true,
  );
  assert.equal(
    checkMatchesRow(
      { id: "other", name: "LiteLLM", url: "http://172.17.0.24:9000" },
      row,
    ),
    false,
  );
  assert.equal(checkMatchesRow({ url: "http://172.17.0.24:9000" }, row), false);
});
