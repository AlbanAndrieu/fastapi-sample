// OWNER-only H05 version evidence. Never loaded by the public directory.
const ENDPOINT = "/api/homelab/versions";
const VISIBLE = new Set(["drift", "behind", "different", "pending", "eol"]);
const UPGRADE_REVIEW = new Set([
  "catalog_update_review",
  "deployment_update_review",
  "branch_review",
]);

// Défaut Compose « ${VAR:-défaut} », résolu comme _DEFAULT_TAG côté backend.
const COMPOSE_DEFAULT = /\$\{[A-Z_][A-Z_0-9]*:-([a-zA-Z0-9._/:@-]+)\}/g;
const RENOVATE_PR =
  /^https:\/\/github\.com\/AlbanAndrieu\/nabla-compose\/pull\/([0-9]+)$/;

// Référence d'image lisible : tag affiché, digest tronqué, référence complète en title.
export function imageParts(value) {
  if (typeof value !== "string" || !value.trim()) return null;
  const full = value.trim().replace(COMPOSE_DEFAULT, "$1");
  const [name, digest = ""] = full.split("@", 2);
  const slash = name.lastIndexOf("/");
  const colon = name.lastIndexOf(":");
  const tagged = colon > slash;
  return {
    full,
    repo: tagged ? name.slice(0, colon) : name,
    tag: tagged ? name.slice(colon + 1) : "",
    digest: digest.replace(/^sha256:/, "").slice(0, 12),
  };
}

// Compteurs lisibles ; une valeur absente reste « — » / unknown, jamais 0 vert.
export function versionCounters(data) {
  const totals = data?.summary || {};
  const counter = (label, value, bad) => {
    const known = Number.isSafeInteger(value);
    return {
      label,
      value: known ? value : "—",
      severity: !known ? "unknown" : value > 0 ? bad : "ok",
    };
  };
  const scan = data?.renovateScanState ?? "unknown";
  return [
    counter("Catalog drift", totals.catalogDrift, "warn"),
    counter("LTS behind", totals.ltsBehind, "warn"),
    counter("LTS upgrades to review", totals.ltsMissingUpgrades, "warn"),
    counter("Runtime EOL", totals.runtimeEol, "fail"),
    counter("Renovate PRs", totals.renovateOpenPrCount, "warn"),
    {
      label: "Renovate scan",
      value: scan,
      severity:
        scan === "success"
          ? "ok"
          : scan === "failed"
            ? "fail"
            : ["stale", "skipped", "not_run"].includes(scan)
              ? "warn"
              : "unknown",
    },
    counter("Renovate unverified", totals.renovateUnknown, "unknown"),
    counter("Catalog unverified", totals.catalogUnknown, "unknown"),
  ];
}

function renderCounters(panel, data) {
  panel.querySelector("[data-version-counters]")?.remove();
  const grid = document.createElement("div");
  grid.dataset.versionCounters = "true";
  grid.className = "service-version-counters";
  for (const item of versionCounters(data)) {
    const tile = document.createElement("div");
    tile.className = `service-version-counter service-version-counter--${item.severity}`;
    const value = document.createElement("strong");
    value.textContent = String(item.value);
    const label = document.createElement("span");
    label.textContent = item.label;
    if (item.label === "Renovate PRs") {
      const link = document.createElement("a");
      link.href =
        "https://github.com/AlbanAndrieu/nabla-compose/pulls?q=is%3Apr+is%3Aopen+author%3Aapp%2Ffastapi-sample-renovate";
      link.textContent = item.label;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      label.replaceChildren(link);
    }
    tile.append(value, label);
    grid.appendChild(tile);
  }
  panel.querySelector("[data-version-filter]")?.before(grid);
}

// Provenance de la version observée : lecture TrueNAS directe ou lot signé du Relay (Cloud).
// L'âge est celui de l'observation d'origine, jamais remis à zéro.
export function observedProvenance(item) {
  if (item?.observedSource !== "relay") return "";
  const age =
    item.observedAgeSeconds == null
      ? Number.NaN
      : Number(item.observedAgeSeconds);
  if (!Number.isFinite(age) || age < 0) return "via Relay · age unknown";
  return `via Relay · ${age < 120 ? `${Math.round(age)} s` : `${Math.round(age / 60)} min`}`;
}

function imageCell(row, value) {
  const item = document.createElement("td");
  const parts = imageParts(value);
  if (!parts) {
    item.textContent = "—";
  } else {
    item.title = parts.full;
    const tag = document.createElement("code");
    tag.textContent = parts.tag || parts.repo.split("/").pop();
    item.appendChild(tag);
    if (parts.digest) {
      const digest = document.createElement("small");
      digest.className = "service-version-digest";
      digest.textContent = ` @${parts.digest}…`;
      item.appendChild(digest);
    }
  }
  row.appendChild(item);
  return item;
}

function badgeCell(row, state) {
  const item = document.createElement("td");
  const badge = document.createElement("span");
  const value = state ?? "unknown";
  const kind =
    value === "match" ? "ok" : VISIBLE.has(value) ? "warn" : "unknown";
  badge.className = `service-version-badge service-version-badge--${kind}`;
  badge.textContent = value;
  item.appendChild(badge);
  row.appendChild(item);
  return item;
}

function cell(row, value) {
  const item = document.createElement("td");
  item.textContent = value == null ? "—" : String(value);
  row.appendChild(item);
  return item;
}

function renderTable(panel, report, scope) {
  const selected = (report.services || []).filter(
    (item) =>
      scope === "all" ||
      (scope === "unknown"
        ? ["unknown", "stale"].includes(item.catalogVersionState) ||
          ["unknown", "stale"].includes(item.ltsState) ||
          item.ltsUpgradeAction === "unknown" ||
          item.renovateState === "unknown" ||
          ["unknown", "stale"].includes(item.runtimeSupportState)
        : scope === "lts"
          ? UPGRADE_REVIEW.has(item.ltsUpgradeAction)
          : VISIBLE.has(item.catalogVersionState) ||
            VISIBLE.has(item.ltsState) ||
            VISIBLE.has(item.renovateState) ||
            VISIBLE.has(item.catalogSupportState) ||
            VISIBLE.has(item.runtimeSupportState) ||
            UPGRADE_REVIEW.has(item.ltsUpgradeAction)),
  );
  panel.querySelector("[data-version-table]")?.remove();
  const wrapper = document.createElement("div");
  wrapper.dataset.versionTable = "true";
  wrapper.className = "service-versions-table-scroll";
  const table = document.createElement("table");
  table.className = "service-versions-table";
  const head = document.createElement("thead");
  const headings = document.createElement("tr");
  for (const label of [
    "Service",
    "Catalogue",
    "Observée",
    "Drift",
    "LTS",
    "Support catalogue / runtime",
    "Upgrade LTS",
    "Renovate",
  ]) {
    const th = document.createElement("th");
    th.scope = "col";
    th.textContent = label;
    headings.appendChild(th);
  }
  head.appendChild(headings);
  table.appendChild(head);
  const body = document.createElement("tbody");
  for (const item of selected.slice(0, 250)) {
    const row = document.createElement("tr");
    const nameCell = cell(row, item.name);
    nameCell.title = item.runtimeProvider || "Runtime provider unverified";
    imageCell(row, item.declaredImage);
    const observedCell = imageCell(row, item.observedImage);
    const provenance = observedProvenance(item);
    if (provenance) {
      const note = document.createElement("small");
      note.className = "service-version-digest";
      note.textContent = ` ${provenance}`;
      observedCell.appendChild(note);
    }
    badgeCell(row, item.catalogVersionState);
    const lts = item.ltsVersion
      ? `${item.ltsVersion} · catalog ${item.catalogLtsState ?? "unknown"} / runtime ${item.ltsState ?? "unknown"}`
      : ["no_lts_listed", "no_maintained_lts"].includes(item.ltsPolicyState) ||
          item.ltsState === "not_applicable"
        ? "No maintained LTS"
        : item.ltsSource
          ? "LTS unverified"
          : "No LTS policy declared";
    const ltsCell = cell(row, lts);
    if (item.ltsSource?.startsWith("https://endoflife.date/api/v1/products/")) {
      ltsCell.title = item.ltsSource;
    }
    const support = cell(
      row,
      `${item.catalogSupportState ?? "unknown"} / ${item.runtimeSupportState ?? "unknown"}`,
    );
    support.title = `${item.ltsPolicyState ?? "unknown"} · ${item.lifecycleGeneratedAt ?? "source unverified"}`;
    cell(row, item.ltsUpgradeAction);
    const last = cell(row, item.renovateState);
    const links = Array.isArray(item.renovatePrs) ? item.renovatePrs : [];
    for (const url of links) {
      const number = RENOVATE_PR.exec(url)?.[1];
      if (!number) continue;
      const link = document.createElement("a");
      link.href = url;
      link.textContent = ` PR #${number}`;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      last.appendChild(link);
    }
    body.appendChild(row);
  }
  table.appendChild(body);
  wrapper.appendChild(table);
  if (!selected.length) {
    const note = document.createElement("p");
    note.textContent =
      scope === "issues"
        ? "No confirmed drift or Renovate PR in the available evidence. Unknown is not compliant."
        : "No results for this filter.";
    wrapper.appendChild(note);
  }
  panel.appendChild(wrapper);
}

function ensurePanel() {
  const heading = document.getElementById("health-summary-text");
  const parent = heading?.parentElement;
  if (!parent) return null;
  let panel = document.getElementById("service-version-evidence");
  if (panel) return panel;
  panel = document.createElement("details");
  panel.id = "service-version-evidence";
  panel.className = "service-version-evidence";
  const title = document.createElement("summary");
  title.textContent = "📦 Version drift · catalog / LTS / Renovate — loading";
  title.dataset.versionSummary = "true";
  const explainer = document.createElement("p");
  explainer.textContent =
    "OWNER only. An unknown or stale version is not a pass. LTS is shown only when the catalog declares a reviewed lifecycle product; Renovate requires a matching image patch; no pending PR is not proof of no available updates. Off-LAN (Cloud), the observed version comes only from the signed TrueNAS Relay: older than 15 min = stale, never a pass.";
  const filter = document.createElement("select");
  filter.setAttribute("aria-label", "Version evidence filter");
  filter.dataset.versionFilter = "true";
  for (const [value, label] of [
    ["issues", "Drift and pending PRs"],
    ["lts", "LTS upgrades to review"],
    ["unknown", "Unverified services"],
    ["all", "All services"],
  ]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    filter.appendChild(option);
  }
  panel.append(title, explainer, filter);
  parent.appendChild(panel);
  return panel;
}

export function installServiceVersionOverview() {
  const panel = ensurePanel();
  if (!panel) return;
  let lastAt = 0;
  let inFlight = false;
  async function refresh() {
    if (inFlight || Date.now() - lastAt < 60_000) return;
    inFlight = true;
    lastAt = Date.now();
    try {
      const response = await fetch(ENDPOINT, {
        method: "GET",
        credentials: "same-origin",
        cache: "no-store",
        signal: AbortSignal.timeout(12_000),
      });
      if (!response.ok) throw new Error("version evidence unavailable");
      const data = await response.json();
      if (
        data.model !== "homelab-service-version-drift" ||
        !Array.isArray(data.services)
      ) {
        throw new Error("unrecognized version evidence");
      }
      const totals = data.summary || {};
      // Résumé court ; le détail passe dans la grille de compteurs.
      panel.querySelector("[data-version-summary]").textContent =
        `📦 Versions · ${totals.catalogDrift ?? "—"} drift · ${totals.renovateOpenPrCount ?? "—"} Renovate PR · ${totals.catalogUnknown ?? "—"} unverified`;
      renderCounters(panel, data);
      const filter = panel.querySelector("[data-version-filter]");
      const redraw = () => renderTable(panel, data, filter.value);
      filter.onchange = redraw;
      redraw();
    } catch {
      panel.querySelector("[data-version-summary]").textContent =
        "📦 Versions · evidence unavailable (NOT_RUN / DENIED)";
    } finally {
      inFlight = false;
    }
  }
  document.addEventListener("health-board-refreshed", () => {
    void refresh();
  });
  void refresh();
}
