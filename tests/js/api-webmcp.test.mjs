import assert from "node:assert/strict";
import test from "node:test";

import {
  buildPublicTools,
  fetchPublicJson,
  installWebMcpTools,
} from "../../nabla/api/assets/api-webmcp.js";

const tool = (name, fetchJson) =>
  buildPublicTools(fetchJson).find((candidate) => candidate.name === name);

test("sans API WebMCP, rien n'est enregistré ni lu", () => {
  let reads = 0;
  const fetchJson = async () => {
    reads += 1;
    return {};
  };
  assert.equal(installWebMcpTools({}, fetchJson), 0);
  assert.equal(installWebMcpTools({ toolManager: {} }, fetchJson), 0);
  assert.equal(reads, 0);
});

test("avec WebMCP, chaque outil public est enregistré", async () => {
  const names = [];
  const win = {
    toolManager: { registerTool: async (t) => names.push(t.name) },
  };
  assert.equal(
    installWebMcpTools(win, async () => null),
    2,
  );
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.deepEqual(names, [
    "get_homelab_public_status",
    "get_fastapi_sample_version",
  ]);
});

test("la lecture est anonyme : credentials omit, sans cache", async () => {
  const oldFetch = globalThis.fetch;
  let options = null;
  globalThis.fetch = async (_path, init) => {
    options = init;
    return { ok: false, json: async () => ({ detail: "secret" }) };
  };
  try {
    assert.equal(await fetchPublicJson("/api/ui/services"), null);
  } finally {
    globalThis.fetch = oldFetch;
  }
  assert.equal(options.credentials, "omit");
  assert.equal(options.cache, "no-store");
});

test("seuls les champs de l'allowlist sortent, même si la source en ajoute", async () => {
  const payload = {
    catalogRevision: "sha256:abc",
    boardState: "fresh",
    relayRows: 194,
    services: [
      {
        name: "Gatus",
        kind: "Component",
        state: "fail",
        serviceType: "monitoring",
        reason: "probe timeout 172.17.0.24",
        sourcePath: "apps/gatus/compose.yml",
        probe: { url: "http://10.0.0.1" },
      },
      {
        name: "Immich",
        kind: "Component",
        state: "bogus",
        serviceType: "media",
      },
    ],
  };
  const output = await tool(
    "get_homelab_public_status",
    async () => payload,
  ).execute({});
  const serialized = JSON.stringify(output);
  for (const leak of ["reason", "sourcePath", "probe", "172.17", "relayRows"]) {
    assert.ok(!serialized.includes(leak), `fuite : ${leak}`);
  }
  assert.deepEqual(Object.keys(output.services[0]).sort(), [
    "kind",
    "name",
    "serviceType",
    "state",
  ]);
  assert.equal(output.services[1].state, "unknown");
});

test("filtres et plafond de résultats bornés", async () => {
  const services = Array.from({ length: 50 }, (_, i) => ({
    name: `svc-${i}`,
    state: i % 2 ? "ok" : "fail",
  }));
  const run = (input) =>
    tool("get_homelab_public_status", async () => ({ services })).execute(
      input,
    );
  assert.equal((await run({ limit: 999 })).services.length, 30);
  assert.equal((await run({ limit: -4 })).services.length, 1);
  assert.ok(
    (await run({ state: "FAIL" })).services.every((s) => s.state === "fail"),
  );
  assert.equal((await run({ query: "svc-49" })).total, 1);
});

test("refus, 404 ou erreur réseau donnent unavailable, jamais down", async () => {
  for (const fetchJson of [
    async () => null,
    async () => Promise.reject(new Error("net")),
  ]) {
    for (const name of [
      "get_homelab_public_status",
      "get_fastapi_sample_version",
    ]) {
      const output = await tool(name, fetchJson).execute({});
      assert.deepEqual(output, { status: "unavailable" });
    }
  }
});

test("la version n'expose ni endpoint MCP ni consignes d'usage", async () => {
  const output = await tool("get_fastapi_sample_version", async () => ({
    service: "fastapi-sample",
    release_version: "1.89.2",
    build_revision: null,
    deployment_id: "08a4",
    mcp: { endpoint: "/mcp" },
    usage: { rss_questions: "…" },
  })).execute();
  assert.deepEqual(output, {
    status: "ok",
    service: "fastapi-sample",
    releaseVersion: "1.89.2",
    buildRevision: null,
  });
});

test("chaque outil porte les champs exigés par l'IDL WebMCP et se déclare sans effet", () => {
  for (const {
    name,
    execute,
    naturalLanguageProperties,
  } of buildPublicTools()) {
    assert.match(name, /^[a-z_]+$/);
    assert.equal(typeof execute, "function");
    for (const field of ["description", "inputSchema", "outputSchema"])
      assert.ok(naturalLanguageProperties[field], `${name}.${field}`);
    assert.deepEqual(naturalLanguageProperties.annotations, {
      effectHint: "none",
    });
  }
});
