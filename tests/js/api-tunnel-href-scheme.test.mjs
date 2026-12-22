import assert from "node:assert/strict";
import { test } from "node:test";

// Les URL des lignes de santé viennent du payload : seul un lien http(s) ou
// relatif peut devenir un href cliquable, jamais javascript: ni data:.
const { tunnelHref } = await import("../../nabla/api/assets/api-health-ui.js");

test("tunnelHref keeps http(s) and relative links", () => {
  assert.equal(
    tunnelHref({ tunnel_url: " https://a.example/ " }),
    "https://a.example/",
  );
  assert.equal(
    tunnelHref({ url: "HTTP://lan.test:8080" }),
    "HTTP://lan.test:8080",
  );
  assert.equal(
    tunnelHref({ href: "/api/homelab/status" }),
    "/api/homelab/status",
  );
});

test("tunnelHref drops script and data schemes", () => {
  assert.equal(tunnelHref({ tunnel_url: "javascript:alert(1)" }), "");
  assert.equal(tunnelHref({ url: " JaVaScRiPt:alert(1)" }), "");
  assert.equal(tunnelHref({ href: "data:text/html,<script>1</script>" }), "");
  assert.equal(tunnelHref({}), "");
});
