export const PROBE_COLUMNS = [
  // Follow the request path. Columns report evidence, not assumptions.
  ["dns", "🧭", "DNS"],
  ["tcp", "🔌", "TCP"],
  ["tls", "🔒", "TLS"],
  ["http", "🌐", "HTTP"],
  ["cloudflare", "☁️", "Tunnel"],
  ["access", "🛡️", "Access"],
  ["service-token", "🔑", "Token"],
  ["api", "⚙️", "API"],
  ["websocket", "↔", "WebSocket"],
  ["metrics", "📊", "Metrics"],
  ["gatus", "🩺", "Gatus"],
  ["prometheus", "📈", "Prometheus"],
  ["policy", "🛡️", "Policy"],
];

const ROW_SELECTOR = "[data-service-filter-target]";
let scheduled = false;
const HISTORY_TTL_MS = 180000;
const MAX_SERVICE_HISTORY = 512;
const probeHistory = new Map();
let historyInvalidated = false;

// A missing sample is not a new verdict. Preserve its last observed label,
// visibly mark it historical, and expire it rather than showing stale green.
export function retainProbeSlots(previous, current, now = Date.now()) {
  const result = new Map();
  for (const [kind] of PROBE_COLUMNS) {
    const next = current.get(kind);
    const old = previous?.get(kind);
    if (next && (next.disabled || next.observed)) {
      result.set(kind, { ...next, seenAt: now });
    } else if (
      old?.observed &&
      (kind === "policy" || now - old.seenAt <= HISTORY_TTL_MS)
    ) {
      result.set(kind, { ...old, retained: true });
    } else if (next) {
      result.set(kind, next);
    }
  }
  return result;
}

function sourceSnapshot(probe, row, kind) {
  const tone = probeTone(probe);
  return {
    tone,
    state: probeStateLabel(probe),
    detail: probeDetail(probe, probe.dataset.probeKind),
    href: probeHref(probe, row, kind),
    disabled: probe.dataset.probeDisabled === "true",
    // "LAN only by design" describes intent, not a new policy observation.
    observed:
      !["neutral", "unknown"].includes(tone) &&
      !(probe.dataset.probeKind === "policy" && tone === "expected"),
  };
}

function rememberedProbes(row, sources) {
  const identity = [
    row.dataset.serviceKey,
    row.dataset.topologyId,
    row.dataset.serviceUrl,
  ].join("|");
  const current = new Map(
    [...sources].map(([kind, probe]) => [
      kind,
      sourceSnapshot(probe, row, kind),
    ]),
  );
  const history = retainProbeSlots(
    historyInvalidated ? null : probeHistory.get(identity),
    current,
  );
  if (!historyInvalidated && identity !== "||") {
    probeHistory.delete(identity);
    probeHistory.set(identity, history);
    if (probeHistory.size > MAX_SERVICE_HISTORY)
      probeHistory.delete(probeHistory.keys().next().value);
  }
  const slots = new Map();
  for (const [kind, evidence] of history) {
    const source = sources.get(kind);
    if (!evidence.retained) {
      if (source) slots.set(kind, source);
      continue;
    }
    const placeholder = document.createElement("span");
    placeholder.className = `service-probe service-probe--${evidence.tone || "unknown"}`;
    placeholder.dataset.probeKind = kind;
    placeholder.dataset.probeRetained = evidence.state;
    if (evidence.href) placeholder.dataset.probeHref = evidence.href;
    placeholder.title = `Last observed: ${evidence.detail}; current observation missing (historical, not live).`;
    slots.set(kind, placeholder);
  }
  return slots;
}

function probeTone(probe) {
  if (!probe || probe.dataset.probePlaceholder === "true") return "neutral";
  if (probe.dataset.probeDisabled === "true") return "neutral";
  const tone = [...probe.classList]
    .find((name) => name.startsWith("service-probe--"))
    ?.replace("service-probe--", "");
  // "info" is an expected auth challenge: both render as expected (blue).
  if (tone === "info") return "expected";
  return ["ok", "warn", "fail", "unknown", "neutral", "expected"].includes(tone)
    ? tone
    : "unknown";
}

function probeStateLabel(probe) {
  if (probe?.dataset.probeRetained)
    return `Last ${probe.dataset.probeRetained}`;
  if (!probe || probe.dataset.probePlaceholder === "true") {
    return "Not sampled";
  }
  if (probe.dataset.probeDisabled === "true")
    return probe.dataset.probeNotApplicable === "true" ? "N/A" : "Disabled";
  return {
    ok: "Pass",
    warn: "Warning",
    fail: "Failed",
    unknown: "Unknown",
    neutral: "Unconfirmed",
    expected: "Expected",
  }[probeTone(probe)];
}

function sourceProbes(row) {
  const byKind = new Map();
  for (const probe of row.querySelectorAll(
    ".service-probe[data-probe-kind]:not([data-probe-grid-copy])",
  )) {
    const originalKind = String(probe.dataset.probeKind || "").trim();
    const kind = originalKind === "exporter" ? "metrics" : originalKind;
    if (!kind) continue;
    const current = byKind.get(kind);
    const currentWeak =
      !current ||
      current.dataset.probePlaceholder === "true" ||
      current.dataset.probeDisabled === "true";
    const candidateStrong =
      probe.dataset.probePlaceholder !== "true" &&
      probe.dataset.probeDisabled !== "true";
    if (
      !current ||
      (currentWeak && candidateStrong) ||
      (originalKind === "metrics" && current.dataset.probeKind === "exporter")
    )
      byKind.set(kind, probe);
  }
  return byKind;
}

function probeDetail(probe, label, row, kind) {
  if (!probe) {
    if (kind === "api")
      return row?.dataset.declaredApi === "true"
        ? "API declared; no fresh functional sample (credentials, endpoint or probe budget may be required)."
        : "No API probe endpoint declared or observed; service may still provide an API.";
    if (kind === "tcp" && row?.dataset.internalProbeExecution)
      return `LAN TCP probe: ${row.dataset.internalProbeExecution}; public transport evidence is separate.`;
    if (
      kind === "tls" &&
      row?.dataset.declaredProtocol &&
      row.dataset.declaredProtocol !== "HTTPS"
    )
      return "No declared HTTPS route; TLS needs a separately configured endpoint or actual handshake.";
    if (kind === "http" && row?.dataset.declaredProtocol === "TCP")
      return "Native TCP service; HTTP is not the declared protocol.";
    if (
      ["cloudflare", "access", "service-token"].includes(kind) &&
      row?.dataset.externalHosted === "true"
    )
      return "Hosted externally; homelab Tunnel / Access do not apply.";
    if (["gatus", "prometheus", "metrics"].includes(kind))
      return "No fresh matching monitoring result; inspect provider target/series configuration and collector availability.";
    return `${label} probe evidence is not available in the current snapshot.`;
  }
  return (
    probe.getAttribute("aria-label") ||
    probe.title ||
    `${label} probe evidence is available.`
  );
}

// Links only navigate from the existing diagnostics view; never issue probes.
const PROVIDER_LINKS = {
  cloudflare: "https://one.dash.cloudflare.com/",
  access: "https://one.dash.cloudflare.com/",
  "service-token": "https://one.dash.cloudflare.com/",
  gatus: "https://gatus.albandrieu.com/",
  prometheus: "https://prometheus.albandrieu.com/",
  policy:
    "https://github.com/AlbanAndrieu/nabla-compose/blob/master/catalog/catalog-info.yaml",
};

export function safeProbeHref(raw) {
  try {
    const url = new URL(raw);
    if (
      !["http:", "https:"].includes(url.protocol) ||
      url.username ||
      url.password
    )
      return "";
    // Probe query strings may contain credentials. Link to the read-only path.
    url.search = "";
    url.hash = "";
    return url.href;
  } catch {
    return "";
  }
}

function probeHref(probe, row, kind) {
  const available = probe && probe.dataset.probePlaceholder !== "true";
  if (!available && kind !== "policy") return "";
  return (
    safeProbeHref(probe?.dataset.probeHref || probe?.getAttribute("href")) ||
    safeProbeHref(PROVIDER_LINKS[kind]) ||
    (["http", "tls"].includes(kind)
      ? safeProbeHref(row.dataset.serviceUrl)
      : "")
  );
}

const PROBE_PHASES = [
  ["Network", ["dns", "tcp", "tls"]],
  ["Edge", ["http", "cloudflare", "access", "service-token"]],
  ["Service", ["api", "websocket", "metrics", "gatus", "prometheus", "policy"]],
];

export function observedProbes(byKind) {
  return PROBE_PHASES.map(([name, kinds]) => [
    name,
    kinds.map((kind) => [kind, byKind.get(kind)]),
  ]);
}

function updateCell(grid, row, kind, source) {
  const [, icon, label] = PROBE_COLUMNS.find(([id]) => id === kind);
  const href = probeHref(source, row, kind);
  const state = probeStateLabel(source);
  const tone = probeTone(source);
  const detail = probeDetail(source, label, row, kind);
  const accessibleName = `${label}: ${state}: ${detail}${href ? " · open in new tab" : ""}`;
  let cell = grid.querySelector(`[data-probe-column-kind="${kind}"]`);
  if (!cell || (cell.getAttribute("href") || "") !== href) {
    const replacement = document.createElement(href ? "a" : "div");
    replacement.dataset.probeColumnKind = kind;
    replacement.dataset.probeGridCopy = "true";
    replacement.dataset.probeKind = kind;
    if (href) {
      replacement.href = href;
      replacement.target = "_blank";
      replacement.rel = "noopener noreferrer";
    }
    const iconNode = document.createElement("span");
    iconNode.className = "service-probe-table-icon";
    iconNode.setAttribute("aria-hidden", "true");
    iconNode.textContent = icon;
    const labelNode = document.createElement("span");
    labelNode.className = "service-probe-table-label";
    labelNode.textContent = label;
    const stateNode = document.createElement("span");
    stateNode.className = "service-probe-table-state";
    replacement.append(iconNode, labelNode, stateNode);
    if (cell) cell.replaceWith(replacement);
    else grid.appendChild(replacement);
    cell = replacement;
  }
  const className = `service-probe-table-cell service-probe-table-cell--${tone}`;
  if (cell.className !== className) cell.className = className;
  if (cell.title !== accessibleName) cell.title = accessibleName;
  if (cell.getAttribute("aria-label") !== accessibleName)
    cell.setAttribute("aria-label", accessibleName);
  const stateNode = cell.querySelector(".service-probe-table-state");
  if (stateNode.textContent !== state) stateNode.textContent = state;
}

function renderProbePath(visuals, row, sources) {
  let path = visuals.querySelector(":scope > .service-probe-path");
  if (!path) {
    path = document.createElement("div");
    path.className = "service-probe-path";
    path.setAttribute("role", "group");
    path.setAttribute("aria-label", "Observed diagnostic protocol path");
    const heading = document.createElement("strong");
    heading.className = "service-probe-path-heading";
    heading.textContent = "Observed protocol path";
    path.appendChild(heading);
    visuals.appendChild(path);
  }
  for (const [phase, entries] of observedProbes(sources)) {
    let section = path.querySelector(`[data-probe-phase="${phase}"]`);
    if (!section) {
      section = document.createElement("div");
      section.className = "service-probe-path-phase";
      section.dataset.probePhase = phase;
      const label = document.createElement("strong");
      label.className = "service-probe-path-phase-label";
      label.textContent = phase;
      const grid = document.createElement("div");
      grid.className = "service-probe-table";
      grid.setAttribute("role", "group");
      grid.setAttribute("aria-label", phase + " probe evidence");
      section.append(label, grid);
      path.appendChild(section);
    }
    const grid = section.querySelector(".service-probe-table");
    for (const [kind, source] of entries) updateCell(grid, row, kind, source);
  }
}

let cloudWan = null;
let cloudWanById = new Map();

export function cloudWanSummary(slot) {
  if (!slot) return "WAN not sampled";
  if (slot.reason !== "observed")
    return `WAN ${slot.reason.replaceAll("_", " ")}`;
  const axes = Object.entries(slot.axes || {}).map(
    ([axis, state]) =>
      `${axis.toUpperCase()} ${state === "denied" && axis === "access" && slot.accessExpected ? "expected denial" : state.replaceAll("_", " ")}`,
  );
  const age = Number.isFinite(slot.ageSeconds)
    ? ` · ${Math.floor(slot.ageSeconds / 60)} min ago`
    : "";
  return `Cloud WAN${slot.stale ? " · historical" : ""}${age} · ${axes.join(" · ")}`;
}

export function setCloudWanEvidence(snapshot) {
  cloudWan = snapshot?.cloudExternalRelay || null;
  cloudWanById = new Map(
    (cloudWan?.slots || []).map((slot) => [slot.id, slot]),
  );
  const anchor = document.getElementById("health-board-freshness");
  let summary = document.getElementById("cloud-wan-relay-summary");
  if (cloudWan && anchor?.parentElement) {
    if (!summary) {
      summary = document.createElement("p");
      summary.id = "cloud-wan-relay-summary";
      summary.className = "health-board-meta";
      anchor.parentElement.appendChild(summary);
    }
    const coverage = Number.isInteger(cloudWan.eligible)
      ? ` · ${cloudWan.freshObserved}/${cloudWan.eligible} fresh samples`
      : "";
    const text = `Cloud → TrueNAS WAN relay · ${cloudWan.state.replaceAll("_", " ")}${coverage}`;
    if (summary.textContent !== text) summary.textContent = text;
  } else summary?.remove();
  schedule();
}

function renderCloudWan(visuals, row) {
  const slot =
    cloudWanById.get(row.dataset.topologyId) ||
    cloudWanById.get(row.dataset.serviceKey);
  let panel = visuals.querySelector(":scope > .service-cloud-wan");
  if (!cloudWan || (!slot && row.dataset.exposureScope !== "external")) {
    panel?.remove();
    return;
  }
  if (!panel) {
    panel = document.createElement("p");
    panel.className = "service-cloud-wan";
    visuals.appendChild(panel);
  }
  const text = cloudWanSummary(slot);
  const local = row.dataset.semanticStatus || "unknown";
  const label = `Local · ${local} | ${text}`;
  if (panel.textContent !== label) panel.textContent = label;
  const tone =
    slot?.stale || slot?.reason !== "observed"
      ? "unknown"
      : Object.values(slot.axes || {}).includes("fail")
        ? "fail"
        : Object.values(slot.axes || {}).includes("warn")
          ? "warn"
          : "observed";
  if (panel.dataset.tone !== tone) panel.dataset.tone = tone;
}

function renderCardGrid(row) {
  const primary = row.querySelector(":scope .health-row-primary");
  if (!primary) return;
  const current = sourceProbes(row);
  const sources = rememberedProbes(row, current);
  let visuals = row.querySelector(":scope > .service-probe-visuals");
  if (!visuals) {
    visuals = document.createElement("div");
    visuals.className = "service-probe-visuals";
    row.appendChild(visuals);
  }
  renderProbePath(visuals, row, sources);
  renderCloudWan(visuals, row);
  const kinds = [...current.entries()]
    .filter(([, probe]) => probe.dataset.probePlaceholder !== "true")
    .map(([kind]) => kind)
    .join(" ");
  if (row.dataset.probeKinds !== kinds) row.dataset.probeKinds = kinds;
  if (row.dataset.probeGridReady !== "true")
    row.dataset.probeGridReady = "true";
}

// The detail drawer owns #service-detail-evidence; a second writer there made
// the block alternate between two layouts on every refresh.
function render() {
  scheduled = false;
  for (const row of document.querySelectorAll(ROW_SELECTOR))
    renderCardGrid(row);
}

function schedule() {
  if (scheduled) return;
  scheduled = true;
  window.requestAnimationFrame(render);
}

function observe() {
  const board = document.getElementById("health-board");
  if (board) {
    new MutationObserver(schedule).observe(board, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: [
        "class",
        "data-probe-kind",
        "data-probe-disabled",
        "data-probe-href",
        "href",
      ],
    });
  }
}

export function installHealthUiProbeGrid() {
  observe();
  document.addEventListener("health-board-refreshed", () => {
    historyInvalidated = false;
    schedule();
  });
  document.addEventListener("health-board-history-invalidated", () => {
    historyInvalidated = true;
    probeHistory.clear();
    schedule();
  });
  document.addEventListener("owner-session-changed", (event) => {
    if (event.detail?.authenticated !== true) {
      probeHistory.clear();
      setCloudWanEvidence(null);
    }
  });
  document.addEventListener("service-filter-changed", schedule);
  schedule();
}
