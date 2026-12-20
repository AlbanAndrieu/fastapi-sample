import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const asset = (name) =>
  readFileSync(
    new URL(`../../nabla/api/assets/${name}`, import.meta.url),
    "utf8",
  );

test("a section unavailable on one observer links to the same section on the other", () => {
  const links = asset("api-observer-links.js");
  assert.match(
    links,
    /fastapi-sample\.albandrieu\.com\/api\?operator=1&ui_full=1&health=down/,
  );
  assert.match(
    links,
    /fastapi-sample\.fastapicloud\.dev\/api\?operator=1&ui_full=1"/,
  );
  assert.match(links, /rel = "noopener noreferrer"/);
  // Le lien est construit en DOM (textContent), jamais par concaténation HTML.
  assert.doesNotMatch(links, /innerHTML/);
  assert.match(
    asset("api-crowdsec-decisions.js"),
    /data\.state === "not_observed"[\s\S]*"crowdsec-decisions"/,
  );
  assert.match(
    asset("api-health-ui-operator-followup.js"),
    /"truenas-probe-dashboard"/,
  );
  assert.match(
    asset("api-sickz.js"),
    /CLOUD_OPERATOR_URL,\s*"sickz-board-title"/,
  );
});
