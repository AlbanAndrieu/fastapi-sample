import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { runInNewContext } from "node:vm";

const source = readFileSync(
  fileURLToPath(
    new URL(
      "../../nabla/api/assets/api-service-version-evidence.js",
      import.meta.url,
    ),
  ),
  "utf8",
);
const { imageParts, versionCounters, observedProvenance } = runInNewContext(
  `${source.replace(/^export /gm, "")}\n({ imageParts, versionCounters, observedProvenance })`,
);

test("Compose default is resolved and the digest is shortened", () => {
  const parts = imageParts(
    "${DEFECTDOJO_NGINX_IMAGE:-defectdojo/defectdojo-nginx:2.53.0@sha256:dfc78638ba09530ebf85bbf6a89465496f4e71510104a4acf8ee8cd29d6f1ac8}",
  );
  assert.equal(parts.tag, "2.53.0");
  assert.equal(parts.repo, "defectdojo/defectdojo-nginx");
  assert.equal(parts.digest, "dfc78638ba09");
  assert.ok(!parts.full.includes("${"));
});

test("registry port is not mistaken for a tag", () => {
  const parts = imageParts("localhost:5000/nabla/app");
  assert.equal(parts.tag, "");
  assert.equal(parts.repo, "localhost:5000/nabla/app");
  assert.equal(imageParts(""), null);
  assert.equal(imageParts(null), null);
});

test("counters keep missing evidence unknown and color by severity", () => {
  const counters = Object.fromEntries(
    versionCounters({
      renovateScanState: "success",
      summary: {
        catalogDrift: 1,
        ltsBehind: 0,
        runtimeEol: 2,
        renovatePending: 0,
        renovateUnknown: 12,
        catalogUnknown: 79,
      },
    }).map((item) => [item.label, item]),
  );
  assert.equal(counters["Catalog drift"].severity, "warn");
  assert.equal(counters["LTS behind"].severity, "ok");
  assert.equal(counters["Runtime EOL"].severity, "fail");
  assert.equal(counters["Renovate scan"].severity, "ok");
  // Absence de preuve : jamais un zéro vert.
  assert.equal(counters["LTS upgrades to review"].value, "—");
  assert.equal(counters["LTS upgrades to review"].severity, "unknown");
  assert.equal(counters["Catalog unverified"].severity, "unknown");
  const failedScan = versionCounters({ renovateScanState: "failure" });
  assert.equal(
    failedScan.find((item) => item.label === "Renovate scan").severity,
    "unknown",
  );
});

test("Renovate PR links stay scoped to nabla-compose and show the number", () => {
  assert.ok(source.includes("PR #${number}"));
  assert.ok(source.includes("author%3Aapp%2Ffastapi-sample-renovate"));
  assert.ok(source.includes("AlbanAndrieu\\/nabla-compose\\/pull"));
});

test("observed version provenance names the Relay and its age", () => {
  assert.equal(
    observedProvenance({ observedSource: "relay", observedAgeSeconds: 600 }),
    "via Relay · 10 min",
  );
  assert.equal(
    observedProvenance({ observedSource: "relay", observedAgeSeconds: 45 }),
    "via Relay · 45 s",
  );
  // Âge absent : jamais présenté comme frais.
  assert.equal(
    observedProvenance({ observedSource: "relay" }),
    "via Relay · age unknown",
  );
  assert.equal(
    observedProvenance({ observedSource: "relay", observedAgeSeconds: null }),
    "via Relay · age unknown",
  );
  assert.equal(observedProvenance({ observedSource: "truenas" }), "");
  assert.equal(observedProvenance(null), "");
});
