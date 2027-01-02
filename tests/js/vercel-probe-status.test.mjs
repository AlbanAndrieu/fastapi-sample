import assert from "node:assert/strict";
import { test } from "node:test";
import { httpObservationTone } from "../../nabla/api/assets/api-service-http-auth.js";

test("Vercel anonymous 429 is failed even when the bypass is healthy", () => {
  for (const site of ["site-alban", "site-bababou"]) {
    assert.equal(
      httpObservationTone(
        {
          http_status: 429,
          authenticated_http_status: 200,
          vercel_bypass_state: "pass",
        },
        site,
      ),
      "fail",
    );
    assert.equal(httpObservationTone({ http_status: 200 }, site), "ok");
  }
  assert.equal(httpObservationTone({ http_status: 429 }, "unrelated"), "warn");
});
