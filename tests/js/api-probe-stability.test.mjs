import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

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
