import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { runInNewContext } from "node:vm";

const source = readFileSync(
  fileURLToPath(
    new URL("../../nabla/api/assets/api-crypto-evidence.js", import.meta.url),
  ),
  "utf8",
);
const bootstrap = readFileSync(
  fileURLToPath(
    new URL("../../nabla/api/assets/api-health.js", import.meta.url),
  ),
  "utf8",
);
const coordinator = readFileSync(
  fileURLToPath(
    new URL(
      "../../nabla/api/assets/api-owner-evidence-overviews.js",
      import.meta.url,
    ),
  ),
  "utf8",
);
const { summarizeCryptoEvidence, REPORT_LINKS } = runInNewContext(
  `${source.replace(/^export /gm, "")}\n({ summarizeCryptoEvidence, REPORT_LINKS })`,
);

test("H13 crypto panel is installed only with an authenticated OWNER", () => {
  assert.ok(
    bootstrap.includes(
      'import { installOwnerEvidenceOverviews } from "./api-owner-evidence-overviews.js"',
    ),
  );
  assert.ok(
    bootstrap.includes("if (authenticated) installOwnerEvidenceOverviews()"),
  );
  assert.ok(
    coordinator.includes(
      'import { installCryptoEvidenceOverview } from "./api-crypto-evidence.js"',
    ),
  );
  assert.ok(coordinator.includes("installServiceVersionOverview()"));
  assert.ok(coordinator.includes("installCryptoEvidenceOverview()"));
  assert.ok(
    !bootstrap.includes("if (readable) installOwnerEvidenceOverviews()"),
  );
  assert.ok(source.includes('credentials: "same-origin"'));
  assert.ok(source.includes('cache: "no-store"'));
  assert.ok(source.includes("response.ok"));
  assert.ok(!source.includes("innerHTML"));
  assert.ok(!source.includes("localStorage"));
});

test("no report or stale evidence is not silently mapped to compliant", () => {
  const absent = summarizeCryptoEvidence({
    model: "homelab-crypto-evidence",
    status: "NOT_RUN",
    segments: [],
  });
  assert.equal(absent.status, "NOT_RUN");
  assert.equal(absent.rows.length, 0);
  assert.match(absent.summary, /No fresh validated/);
});

test("valid private evidence preserves coverage and policy uncertainties", () => {
  const result = summarizeCryptoEvidence({
    model: "homelab-crypto-evidence",
    status: "REPORT_AVAILABLE",
    observed_at: "2026-12-13T18:00:00+00:00",
    compliance_verified: false,
    enforcement_verified: false,
    segments: [
      { id: "pqcscan-tls", segment: "wan-edge", coverage: "NOT_RUN" },
      {
        id: "testssl",
        segment: "wan-edge",
        coverage: "OBSERVED_NOT_CERTIFIED",
      },
    ],
    external_tls_policy_counts: {
      UNKNOWN: 2,
      REVIEW_LEGACY_PROTOCOL: 1,
    },
  });
  assert.equal(result.status, "REPORT_AVAILABLE");
  assert.equal(result.rows.length, 2);
  assert.equal(result.rows[0].coverage, "NOT_RUN");
  assert.equal(result.tls.length, 2);
  assert.match(result.summary, /no compliance or enforcement/);
});

test("unknown source fields and unsafe counters cannot surface in the UI", () => {
  const valid = {
    model: "homelab-crypto-evidence",
    status: "REPORT_AVAILABLE",
    compliance_verified: false,
    enforcement_verified: false,
    segments: [
      {
        id: "testssl",
        segment: "wan-edge",
        coverage: "NOT_RUN",
        secret: "DO_NOT_COPY",
      },
    ],
    external_tls_policy_counts: null,
  };
  assert.equal(
    JSON.stringify(summarizeCryptoEvidence(valid)).includes("DO_NOT_COPY"),
    false,
  );
  assert.equal(
    summarizeCryptoEvidence({
      ...valid,
      external_tls_policy_counts: { FAKE_SUCCESS: 0 },
    }).status,
    "UNVERIFIED",
  );
  assert.equal(
    summarizeCryptoEvidence({
      ...valid,
      segments: [{ id: "malicious", segment: "wan-edge", coverage: "PASSED" }],
    }).status,
    "UNVERIFIED",
  );
  assert.equal(
    summarizeCryptoEvidence({ ...valid, compliance_verified: true }).status,
    "UNVERIFIED",
  );
});

test("scan and DefectDojo links point only to reviewed public repositories", () => {
  assert.ok(REPORT_LINKS.length >= 3);
  for (const [label, href] of REPORT_LINKS) {
    assert.ok(label.length > 0);
    // Jamais d'adresse LAN ni d'hôte privé synthétisé dans un asset public.
    assert.match(
      href,
      /^https:\/\/(github\.com\/AlbanAndrieu\/(nabla-compose|fastapi-sample)\/|defectdojo\.int\.albandrieu\.com\/$)/,
    );
    assert.doesNotMatch(href, /\d+\.\d+\.\d+\.\d+/);
  }
  assert.ok(REPORT_LINKS.some(([label]) => label.startsWith("TLS scan")));
  assert.ok(REPORT_LINKS.some(([label]) => label.startsWith("SSH audit")));
  assert.ok(REPORT_LINKS.some(([label]) => label.startsWith("DefectDojo UI")));
});
