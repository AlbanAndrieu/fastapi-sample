import assert from "node:assert/strict";
import test from "node:test";

function fakeElement() {
  return {
    dataset: {},
    hidden: false,
    append() {},
    appendChild() {},
    replaceChildren() {},
    addEventListener() {},
  };
}

test("an idle visible tab stops presenting its last read as current", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout", "Date"], now: 1_000_000 });
  const elements = {};
  let reads = 0;
  globalThis.document = {
    hidden: false,
    getElementById: (id) => {
      if (!id.startsWith("public-services-")) return null;
      elements[id] ??= fakeElement();
      return elements[id];
    },
    createElement: fakeElement,
    createDocumentFragment: fakeElement,
    addEventListener() {},
  };
  globalThis.window = {
    location: { hostname: "sample.fastapicloud.dev" },
    setTimeout: (...args) => setTimeout(...args),
    clearTimeout: (id) => clearTimeout(id),
    addEventListener() {},
  };
  t.mock.method(globalThis, "fetch", async () => {
    reads += 1;
    return Response.json({
      schemaVersion: 2,
      model: "public-service-overview",
      catalogSource: "backstage-v2",
      boardState: "fresh",
      catalogRevision: `sha256:${"a".repeat(64)}`,
      services: [{ name: "Redis", kind: "Resource", state: "ok" }],
    });
  });
  t.after(() => {
    delete globalThis.document;
    delete globalThis.window;
  });

  const { installPublicServiceOverview } = await import(
    "../../nabla/api/assets/api-public-services.js?expiry"
  );
  await installPublicServiceOverview();
  const summary = elements["public-services-summary"];
  assert.equal(summary.dataset.snapshotKind, "current");

  t.mock.timers.tick(89_000);
  assert.equal(summary.dataset.snapshotKind, "current");
  t.mock.timers.tick(3_000);
  assert.equal(summary.dataset.snapshotKind, "historical");
  assert.match(summary.textContent, /1 OK .* Refresh to confirm/);
  assert.equal(reads, 1, "expiry must not add an idle Cloud read");
});
