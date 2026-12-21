import assert from "node:assert/strict";
import { test } from "node:test";

// Le titre des pastilles de ports vient du payload (/api/sickz) : il doit être échappé avant innerHTML.
test("pfSense port chip title escapes the service policy label", async () => {
  const wrap = { hidden: true, dataset: {}, innerHTML: "" };
  globalThis.document = {
    getElementById: (id) => (id === "sickz-pfsense-wrap" ? wrap : null),
  };
  const { renderPfsenseSection } = await import(
    "../../nabla/api/assets/api-sickz-pfsense.js"
  );

  const checks = {
    pfsense: {
      name: "PfSense",
      pfsense_tcp_ports: { 443: true },
      pfsense_tcp_port_policy: {
        443: { service: 'x" onmouseover="alert(1)', expected_reachable: true },
      },
    },
  };
  assert.equal(
    renderPfsenseSection(
      checks,
      () => "ok",
      () => "detail",
    ),
    "pfsense",
  );
  assert.ok(!wrap.innerHTML.includes('" onmouseover='), wrap.innerHTML);
  assert.ok(wrap.innerHTML.includes("x&quot; onmouseover=&quot;alert(1)"));
});
