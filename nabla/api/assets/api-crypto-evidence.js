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
// UI DefectDojo : nom interne déclaré par la route Traefik de nabla-compose
// (apps/defectdojo/compose.yml), joignable depuis le LAN seulement ; jamais d'IP.
export const REPORT_LINKS = [
  [
    "DefectDojo UI · findings (LAN only)",
    "https://defectdojo.int.albandrieu.com/",
  ],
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
      summary:
        data.status === "NOT_RUN"
          ? "No fresh validated crypto report · private CTEM file is missing or not mounted"
          : data.status === "STALE_OR_MISSING_REPORT"
            ? "No fresh validated crypto report · last report expired (24 h)"
            : "No fresh validated crypto report",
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
  // Fixed rows even without a validated report; a missing count is never zero.
  const wrapper = item(body, "", "div");
  wrapper.className = "service-versions-table-scroll";
  const reports = item(wrapper, "", "table");
  reports.className = "service-versions-table security-scan-table";
  reports.dataset.cryptoReportLinks = "true";
  const headings = item(item(reports, "", "thead"), "", "tr");
  for (const label of [
    "Scan / source",
    "Type",
    "Scanner",
    "Critical",
    "High",
  ]) {
    const th = item(headings, label, "th");
    th.scope = "col";
  }
  const scanRows = [
    ["defectdojo", "Aggregator", "DefectDojo"],
    ["tls", "EASM · TLS", "testssl"],
    ["ssh", "Host / SSH", "ssh-audit"],
    ["compose-trivy", "SCA", "Trivy"],
    ["fastapi-trivy", "SCA", "Trivy"],
    ["fastapi-zap", "DAST", "ZAP"],
  ];
  const rows = item(reports, "", "tbody");
  for (const [index, [label, href]] of REPORT_LINKS.entries()) {
    const [id, type, scanner] = scanRows[index];
    const row = item(rows, "", "tr");
    const anchor = document.createElement("a");
    anchor.href = href;
    anchor.textContent = label;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    item(row, "", "td").appendChild(anchor);
    item(row, type, "td");
    item(row, scanner, "td");
    const finding = data?.scan_findings?.[id];
    for (const severity of ["critical", "high"]) {
      const count = finding?.[severity];
      const confirmed =
        evidence.status === "REPORT_AVAILABLE" &&
        Number.isSafeInteger(count) &&
        count >= 0;
      const cell = item(row, confirmed ? String(count) : "—", "td");
      cell.title = confirmed
        ? "Fresh verified aggregate (indexed findings, not scan completeness)"
        : "No fresh verified indexed finding count";
    }
  }
  item(body, "— = no verified finding count (not zero).", "p");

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
