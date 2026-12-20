// OWNER-only H13 crypto evidence. Pure read-only projection; no scan, raw URL or secrets.
const ENDPOINT = "/api/homelab/crypto-evidence";
const KNOWN_SCANNERS = new Set([
  "testssl",
  "ssh-audit",
  "ssh-key-inventory",
  "pqcscan-ssh",
  "pqcscan-tls",
  "cbomkit-theia",
]);
// Liens statiques vers les sources existantes du scan et des rapports DefectDojo.
// L'UI DefectDojo n'a qu'une exposition LAN sans nom d'hôte au catalogue : aucun lien
// n'est synthétisé vers un backend privé (NOT_RUN tant qu'un hostname n'est pas déclaré).
export const REPORT_LINKS = [
  [
    "TLS scan · External attack surface (testssl, nabla-compose)",
    "https://github.com/AlbanAndrieu/nabla-compose/actions/workflows/external-attack-surface.yml",
  ],
  [
    "SSH audit · LAN script (run from the workstation)",
    "https://github.com/AlbanAndrieu/nabla-compose/blob/master/scripts/security/run-lan-ssh-audit.py",
  ],
  [
    "DefectDojo feed · Compose Trivy handoff",
    "https://github.com/AlbanAndrieu/nabla-compose/actions/workflows/defectdojo-compose-handoff.yml",
  ],
  [
    "DefectDojo feed · FastAPI daily Trivy SCA",
    "https://github.com/AlbanAndrieu/fastapi-sample/actions/workflows/docker-build.yml",
  ],
  [
    "DefectDojo feed · FastAPI ZAP report",
    "https://github.com/AlbanAndrieu/fastapi-sample/actions/workflows/security-zap.yml",
  ],
];
const COUNTER_KEYS = [
  "REVIEW_LEGACY_PROTOCOL",
  "NO_LEGACY_PROTOCOL_INDICATED",
  "UNKNOWN",
];

// Preserve the source's uncertainty. An absent report or policy is never a PASS.
export function summarizeCryptoEvidence(data) {
  if (
    data?.model !== "homelab-crypto-evidence" ||
    typeof data.status !== "string"
  ) {
    return {
      status: "UNVERIFIED",
      summary: "Invalid evidence contract",
      rows: [],
    };
  }
  if (data.status !== "REPORT_AVAILABLE") {
    return {
      status: data.status,
      summary: "No fresh validated crypto report",
      rows: [],
    };
  }
  if (
    !Array.isArray(data.segments) ||
    data.compliance_verified !== false ||
    data.enforcement_verified !== false
  ) {
    return {
      status: "UNVERIFIED",
      summary: "Invalid evidence contract",
      rows: [],
    };
  }
  const rows = [];
  for (const segment of data.segments) {
    if (
      !KNOWN_SCANNERS.has(segment?.id) ||
      typeof segment.segment !== "string" ||
      !/^[a-z0-9-]{1,32}$/.test(segment.segment) ||
      typeof segment.coverage !== "string" ||
      !/^[A-Z_]{1,40}$/.test(segment.coverage)
    ) {
      return {
        status: "UNVERIFIED",
        summary: "Invalid evidence contract",
        rows: [],
      };
    }
    rows.push({
      label: `${segment.id} · ${segment.segment}`,
      coverage: segment.coverage,
    });
  }
  if (rows.length === 0 || rows.length > 32) {
    return {
      status: "UNVERIFIED",
      summary: "Invalid evidence contract",
      rows: [],
    };
  }
  const raw = data.external_tls_policy_counts;
  const tls = [];
  if (raw !== null && raw !== undefined) {
    if (typeof raw !== "object" || Array.isArray(raw)) {
      return {
        status: "UNVERIFIED",
        summary: "Invalid TLS evidence",
        rows: [],
      };
    }
    for (const [key, count] of Object.entries(raw)) {
      if (
        !COUNTER_KEYS.includes(key) ||
        !Number.isSafeInteger(count) ||
        count < 0
      ) {
        return {
          status: "UNVERIFIED",
          summary: "Invalid TLS evidence",
          rows: [],
        };
      }
      tls.push({ label: key, count });
    }
  }
  return {
    status: data.status,
    summary: "Observation only · no compliance or enforcement attestation",
    observedAt: typeof data.observed_at === "string" ? data.observed_at : null,
    rows,
    tls,
  };
}

function item(parent, text, element = "li") {
  const node = document.createElement(element);
  node.textContent = text;
  parent.appendChild(node);
  return node;
}

function render(panel, data) {
  const evidence = summarizeCryptoEvidence(data);
  const title = panel.querySelector("[data-crypto-summary]");
  const body = panel.querySelector("[data-crypto-body]");
  if (!title || !body) return;
  title.textContent = `🔐 TLS / SSH / post-quantum · ${evidence.status}`;
  body.replaceChildren();
  item(body, evidence.summary, "p");
  // Les liens restent visibles même sans rapport : ils mènent au scan, pas à une preuve.
  const links = item(body, "", "ul");
  links.dataset.cryptoReportLinks = "true";
  for (const [label, href] of REPORT_LINKS) {
    const anchor = document.createElement("a");
    anchor.href = href;
    anchor.textContent = label;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    item(links, "").appendChild(anchor);
  }
  item(
    links,
    "DefectDojo UI · NOT_RUN: LAN-only, no hostname declared in the catalogue",
  );
  if (evidence.status !== "REPORT_AVAILABLE") return;
  item(body, `Observed UTC: ${evidence.observedAt || "unverified"}`, "p");
  item(body, "Scanner coverage (NOT_RUN, stale or incomplete ≠ healthy):", "p");
  const list = item(body, "", "ul");
  for (const row of evidence.rows) {
    item(list, `${row.label} — ${row.coverage}`);
  }
  item(
    body,
    "External TLS protocol policy (aggregated; not cipher suites):",
    "p",
  );
  const tls = item(body, "", "ul");
  if (!evidence.tls?.length) {
    item(tls, "Unverified — no protocol summary");
  } else {
    for (const entry of evidence.tls) {
      item(tls, `${entry.label}: ${entry.count}`);
    }
  }
  item(
    body,
    "Cipher suite names, negotiated KEX and certificate algorithms are not included in the current private projection. Do not infer them from these counts.",
    "p",
  );
}

export function installCryptoEvidenceOverview() {
  const heading = document.getElementById("health-summary-text");
  const parent = heading?.parentElement;
  if (!parent || document.getElementById("owner-crypto-evidence")) return;
  const panel = document.createElement("details");
  panel.id = "owner-crypto-evidence";
  panel.className = "service-version-evidence";
  const summary = document.createElement("summary");
  summary.dataset.cryptoSummary = "true";
  summary.textContent = "🔐 TLS / SSH / post-quantum · loading";
  const body = document.createElement("div");
  body.dataset.cryptoBody = "true";
  item(body, "OWNER-only evidence, subject to private source freshness.", "p");
  panel.append(summary, body);
  parent.appendChild(panel);
  let inFlight = false;
  let lastAt = 0;
  async function refresh() {
    if (inFlight || Date.now() - lastAt < 60_000) return;
    inFlight = true;
    lastAt = Date.now();
    try {
      const response = await fetch(ENDPOINT, {
        credentials: "same-origin",
        cache: "no-store",
        signal: AbortSignal.timeout(8_000),
      });
      if (!response.ok) throw new Error("crypto evidence denied");
      render(panel, await response.json());
    } catch {
      render(panel, {
        model: "homelab-crypto-evidence",
        status: "UNVERIFIED",
      });
    } finally {
      inFlight = false;
    }
  }
  document.addEventListener("health-board-refreshed", () => {
    void refresh();
  });
  void refresh();
}
