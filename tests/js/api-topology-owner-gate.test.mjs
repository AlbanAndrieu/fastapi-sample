import assert from "node:assert/strict";
import { test } from "node:test";

import { topologyUnavailableMessage } from "../../nabla/api/assets/api-topology-data.js";

test("un refus 401/403 invite à ouvrir la session propriétaire au lieu d'afficher le code brut", () => {
  for (const status of [401, 403]) {
    const message = topologyUnavailableMessage({
      endpoint: "/api/public-topology",
      error: `HTTP ${status}`,
      status,
    });
    assert.match(message, /owner/i);
    assert.match(message, /\/api/);
    assert.doesNotMatch(message, /HTTP \d{3}/);
  }
});

test("une autre panne garde l'endpoint et l'erreur pour le diagnostic", () => {
  assert.equal(
    topologyUnavailableMessage({
      endpoint: "/api/public-topology",
      error: "HTTP 503",
      status: 503,
    }),
    "Topology unavailable from /api/public-topology: HTTP 503",
  );
  assert.equal(topologyUnavailableMessage({}), "Topology unavailable.");
});
