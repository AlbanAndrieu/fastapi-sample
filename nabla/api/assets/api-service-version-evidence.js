// OWNER-only H05 version evidence. Never loaded by the public directory.
const ENDPOINT = "/api/homelab/versions";
const VISIBLE = new Set(["drift", "behind", "different", "pending", "eol"]);
const UPGRADE_REVIEW = new Set([
  "catalog_update_review",
  "deployment_update_review",
  "branch_review",
]);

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
    cell(row, item.name);
    cell(row, item.declaredImage);
    cell(row, item.observedImage);
    cell(row, item.catalogVersionState);
    const lts = item.ltsVersion
      ? `${item.ltsState} · ${item.ltsVersion}`
      : item.ltsState;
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
      if (
        !/^https:\/\/github\.com\/AlbanAndrieu\/nabla-compose\/pull\/[0-9]+$/.test(
          url,
        )
      )
        continue;
      const link = document.createElement("a");
      link.href = url;
      link.textContent = " PR";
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
    "OWNER only. An unknown or stale version is not a pass. LTS is shown only when the catalog declares a reviewed lifecycle product; Renovate requires a matching image patch; no pending PR is not proof of no available updates.";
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
      panel.querySelector("[data-version-summary]").textContent =
        "📦 Versions · " +
        (totals.catalogDrift || 0) +
        " catalog drift · " +
        (totals.ltsBehind || 0) +
        " LTS behind · " +
        (totals.ltsMissingUpgrades ?? "—") +
        " LTS upgrades to review · " +
        (totals.runtimeEol ?? "—") +
        " runtime EOL · " +
        (totals.renovatePending || 0) +
        " Renovate PR · scan " +
        (data.renovateScanState ?? "unknown") +
        " · " +
        (totals.renovateUnknown ?? "—") +
        " Renovate unverified · " +
        (totals.catalogUnknown || 0) +
        " unverified";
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
