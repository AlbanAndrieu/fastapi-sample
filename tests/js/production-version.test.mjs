import assert from "node:assert/strict";
import test from "node:test";

import {
  compareVersions,
  waitForDeployedVersion,
} from "../../scripts/production-version.mjs";

function fakeClock() {
  let t = 0;
  return {
    now: () => t,
    sleep: async (ms) => {
      t += ms;
    },
  };
}

test("compareVersions orders semantic versions numerically", () => {
  assert.equal(compareVersions("1.73.0", "1.72.9"), 1);
  assert.equal(compareVersions("1.9.0", "1.10.0"), -1);
  assert.equal(compareVersions("1.73.1", "1.73.1"), 0);
});

test("waits for a deployment still in progress, then accepts it", async () => {
  const clock = fakeClock();
  const served = ["1.72.0", "1.72.0", "1.73.0"];
  const version = await waitForDeployedVersion(async () => served.shift(), {
    expected: "1.73.0",
    waitMs: 300_000,
    pollMs: 30_000,
    ...clock,
  });
  assert.equal(version, "1.73.0");
  assert.equal(clock.now(), 60_000);
});

test("a newer production version is not a drift", async () => {
  const version = await waitForDeployedVersion(async () => "1.73.1", {
    expected: "1.73.0",
    waitMs: 0,
    pollMs: 30_000,
    ...fakeClock(),
  });
  assert.equal(version, "1.73.1");
});

test("an older version after the wait budget still fails as a drift", async () => {
  await assert.rejects(
    waitForDeployedVersion(async () => "1.72.0", {
      expected: "1.73.0",
      waitMs: 300_000,
      pollMs: 30_000,
      ...fakeClock(),
    }),
    /Production deployment drift: UI reports 1.72.0, but source declares 1.73.0/,
  );
});
