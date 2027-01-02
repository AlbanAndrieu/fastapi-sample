import assert from "node:assert/strict";
import test from "node:test";
import { exposurePolicyPresentation } from "../../nabla/api/assets/api-service-exposure-policy.js";
import { createServiceInventory } from "../../nabla/api/assets/api-service-inventory.js";

const route = (id, state, extra = {}) => ({
  id,
  name: id,
  state,
  local_state: state,
  effective_state: state,
  ...extra,
});
const snapshot = (services, revision = "r1", state = "fresh") => ({
  catalog_revision: revision,
  state,
  homelab: { services },
});
test("rotating and failed observations keep card identities and last verdict; new failures win", () => {
  const inventory = createServiceInventory();
  const first = inventory.reconcile(
    { checks: { redis: { reachable: true, probe: "redis-ping" } } },
    snapshot([
      route("redis", "ok"),
      route("garage", "ok"),
      route("gatus", "ok"),
    ]),
    0,
  );
  assert.deepEqual(Object.keys(first.checks).sort(), [
    "garage",
    "gatus",
    "redis",
  ]);
  const second = inventory.reconcile(
    { checks: {} },
    snapshot([route("garage", "unknown"), route("gatus", "fail")]),
    30000,
  );
  assert.deepEqual(Object.keys(second.checks).sort(), [
    "garage",
    "gatus",
    "redis",
  ]);
  assert.equal(second.checks.garage.effective_state, "ok");
  assert.equal(second.checks.garage.retained_card, true);
  assert.equal(second.checks.gatus.effective_state, "fail");
  const third = inventory.reconcile(
    { checks: {} },
    snapshot([route("garage", "unknown"), route("gatus", "unknown")]),
    200000,
  );
  assert.equal(third.checks.redis.effective_state, "unknown");
  assert.equal(third.checks.garage.effective_state, "unknown");
  const changed = inventory.reconcile(
    { checks: {} },
    snapshot([route("gatus", "ok")], "r2"),
    210000,
  );
  assert.deepEqual(Object.keys(changed.checks), ["gatus"]);
});
test("explicit external hosting requires contractual review but observed drift still warns", () => {
  const site = { external: true, external_hosted: true };
  const expectedReview = exposurePolicyPresentation(site);
  assert.equal(expectedReview.state, "unknown");
  assert.equal(expectedReview.label, "Provider risk");
  assert.match(expectedReview.detail, /SLA, RPO\/RTO, GDPR/);
  assert.equal(
    exposurePolicyPresentation({ ...site, cloudflare_tunnel_observed: true })
      .state,
    "warn",
  );
  assert.equal(
    exposurePolicyPresentation({ ...site, security_policy_status: "fail" })
      .state,
    "fail",
  );
});

test("cached first paint is historical; missing healthz sample cannot erase catalog evidence", () => {
  const inventory = createServiceInventory();
  const cached = inventory.reconcile(
    { checks: {} },
    { ...snapshot([route("gatus", "ok")], "r1", "stale"), age_seconds: 30 },
    60000,
  );
  assert.equal(cached.checks.gatus.retained_card, true);
  const fresh = inventory.reconcile(
    { checks: { gatus: { state: "unknown" } } },
    snapshot([route("gatus", "ok")]),
    70000,
  );
  assert.equal(fresh.checks.gatus.effective_state, "ok");
  assert.notEqual(fresh.checks.gatus.observation_stale, true);
});
