import { createDisclosureState } from "./api-disclosure-state.js";
import { isRetiredCheck } from "./api-retired-check.js";
import {
  analyzeTopology,
  CRITICALITY_WEIGHT,
  NIST_CSF_FUNCTIONS,
} from "./api-service-classification.js";
import { expectedAnonymousAuth } from "./api-service-http-auth.js";
import { fetchTopology } from "./api-topology-data.js";

const disclosureState = createDisclosureState();
let groupRenderGeneration = 0;
let sickzRenderGeneration = 0;

const GROUPS = [
  {
    key: "core-critical",
    label: "1 · Critical core platform",
    description:
      "Foundations with broad blast radius: storage, runtime, network and orchestration.",
    openWhenHealthy: true,
  },
  {
    key: "services",
    label: "2 · Services & experiments",
    description:
      "User-facing and lab capabilities — the reason this homelab platform exists.",
    openWhenHealthy: true,
  },
  {
    key: "security-controls",
    label: "3 · Security controls",
    description:
      "Security-control health and posture, with NIST CSF 2.0 coverage metadata kept separate from effectiveness or compliance.",
    openWhenHealthy: true,
  },
  {
    key: "shared-core",
    label: "4 · Shared platform & data",
    description:
      "Shared state and platform capabilities used by multiple services.",
  },
  {
    key: "support",
    label: "5 · Observability & support",
    description: "Telemetry, dashboards, exporters and auxiliary components.",
  },
];

const EXTRA_GROUP = {
  key: "external",
  label: "External / optional integrations",
  description:
    "Checks outside the declared homelab dependency graph or not yet mapped to it.",
};

function normalize(value) {
  return String(value || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase();
}

function hostOf(value) {
  if (!value) return "";
  try {
    return new URL(String(value)).hostname.toLowerCase();
  } catch {
    return "";
  }
}

function topologyIndexes(topology) {
  const byId = new Map();
  const byName = new Map();
  const byHost = new Map();
  for (const node of topology?.nodes || []) {
    byId.set(node.id, node);
    byName.set(normalize(node.name), node);
    const host = hostOf(node.url);
    if (host && !/^\d+\.\d+\.\d+\.\d+$/.test(host) && !host.includes(":"))
      byHost.set(host, byHost.has(host) ? null : node);
  }
  return { byId, byName, byHost };
}

function candidateIdFromKey(key) {
  const raw = String(key || "");
  if (raw.startsWith("albandrieu_")) {
    return raw.slice("albandrieu_".length).replaceAll("_", "-");
  }
  return raw.replaceAll("_", "-");
}

function findTopologyNode(row, check, indexes) {
  const idCandidates = [
    check?.service_id,
    check?.id,
    row?.dataset?.serviceKey,
    candidateIdFromKey(row?.dataset?.serviceKey),
  ];
  for (const candidate of idCandidates) {
    if (candidate && indexes.byId.has(String(candidate))) {
      return indexes.byId.get(String(candidate));
    }
  }

  for (const candidate of [
    check?.name,
    check?.display_label,
    row?.dataset?.serviceName,
  ]) {
    const name = normalize(candidate);
    if (name && indexes.byName.has(name)) return indexes.byName.get(name);
  }

  for (const value of [
    check?.url,
    check?.tunnel_url,
    check?.tunnelUrl,
    row?.dataset?.serviceUrl,
    ...(Array.isArray(check?.aliases_probed) ? check.aliases_probed : []),
  ]) {
    const host = hostOf(value);
    if (host && indexes.byHost.get(host)) return indexes.byHost.get(host);
  }
  return null;
}

function resolvedEnvironments(node) {
  const declared = Array.isArray(node?.environments)
    ? node.environments
        .map((environment) =>
          normalize(
            typeof environment === "string" ? environment : environment?.name,
          ),
        )
        .filter(Boolean)
    : [];
  if (declared.length > 0) {
    return { names: [...new Set(declared)], source: "topology" };
  }
  const catalog = normalize(node?.environment);
  if (catalog) return { names: [catalog], source: "catalog" };
  return { names: ["production"], source: "default" };
}

function rowSeverity(row, ignoreSemantic = false) {
  const semantic = ignoreSemantic ? "" : row.dataset.semanticStatus || "";
  if (semantic === "retired") return 5;
  if (semantic === "out-of-reach") return 4;
  if (semantic === "down") return 0;
  if (semantic === "at-risk" || semantic === "degraded") return 1;
  if (semantic === "unknown") return 3;
  if (row.querySelector(".health-led--red")) return 0;
  if (row.querySelector(".health-led--yellow")) return 1;
  if (row.querySelector(".health-led--blue")) return 2;
  if (row.querySelector(".health-led--gray")) return 3;
  return 4;
}

function normalizedHealthState(value) {
  const state = String(value || "")
    .trim()
    .toLowerCase();
  return ["ok", "warn", "fail", "unknown"].includes(state) ? state : "";
}

function postureAtRisk(check) {
  const risk = normalize(check?.risk_state || check?.exposure?.risk_state);
  if (risk === "at_risk" || risk === "at-risk") return true;
  const policy = normalize(check?.policy_status);
  return policy === "warn" || policy === "fail";
}

export function rowStatus(row, check = {}) {
  if (isRetiredCheck(row?.dataset?.serviceKey, check)) return "Retired";
  // Non observable d'ici par conception (ex. Cloud sans voie LAN) : jamais « Down ».
  if (check?.observer_scope === "out_of_scope") return "Out of reach";
  if (normalize(check?.effective_state || check?.state) === "scheduled")
    return "Scheduled";
  // Planned or disabled App that does not answer: grey, never an outage.
  if (check?.not_deployed === true) return "Not deployed";
  const localState = normalizedHealthState(check?.local_state);
  const dependencyState = normalizedHealthState(check?.dependency_state);
  const directState = normalizedHealthState(check?.direct_state);
  const atRisk = postureAtRisk(check);
  const expectedAuth = expectedAnonymousAuth(
    row?.dataset?.topologyId || row?.dataset?.serviceKey,
    check,
  );
  if (
    expectedAuth &&
    String(check.runtime_state || "").toUpperCase() !== "STOPPED" &&
    !(dependencyState === "fail" && check.blocked_by?.length > 0)
  ) {
    // Preserve the security posture signal even when the HTTP 401/403 is
    // expected; a responder is not a functional health success.
    return atRisk ? "At risk" : "Degraded";
  }

  if (localState === "fail") return "Down";
  if (localState === "warn") return "Degraded";
  if (localState === "unknown") return "Unknown";
  if (localState === "ok" && directState === "fail") return "Degraded";
  if (
    localState === "ok" &&
    (["fail", "warn", "unknown"].includes(dependencyState) || atRisk)
  ) {
    return "At risk";
  }
  if (localState === "ok") return "Operational";
  if (atRisk) return "At risk";
  // Not probed from this vantage (LAN skip) or integration not configured:
  // no evidence either way, never a degradation.
  if (check?.skipped === true) return "Unknown";

  const severity = rowSeverity(row, true);
  if (severity === 0) return "Down";
  if (severity === 1 || severity === 2) return "Degraded";
  if (severity === 3) return "Unknown";
  return "Operational";
}

function probeLatencyMs(check) {
  for (const value of [check?.latency_ms, check?.elapsed_ms]) {
    if (value == null) continue;
    const latency = Number(value);
    if (Number.isFinite(latency) && latency >= 0) return Math.round(latency);
  }
  return null;
}

function rowOutcomeOperational(row) {
  return row.dataset.semanticStatus === "operational";
}

function addBadge(target, text, kind) {
  const badge = document.createElement("span");
  badge.className = `health-meta-badge health-meta-badge--${kind}`;
  badge.textContent = text;
  target.appendChild(badge);
}

function decorateRow(row, presentation, check, node) {
  const status = rowStatus(row, check);
  const statusKind = status.toLowerCase().replaceAll(" ", "-");
  const localState = normalizedHealthState(check?.local_state);
  const dependencyState = normalizedHealthState(check?.dependency_state);
  const riskState = normalize(check?.risk_state || check?.exposure?.risk_state);
  const environments = resolvedEnvironments(node);

  // Public topology node identity enables navigation between canonical cards.
  // Never link by a display name or untrusted URL.
  if (node?.id) row.dataset.topologyId = String(node.id);
  else delete row.dataset.topologyId;
  row.dataset.presentationRole = presentation.role;
  row.dataset.criticality = presentation.criticality;
  row.dataset.presentationGroup = presentation.group;
  row.dataset.semanticStatus = statusKind;
  row.dataset.localState = localState;
  row.dataset.dependencyState = dependencyState;
  row.dataset.riskState = riskState;
  row.dataset.downstreamCount = String(presentation.transitiveDependents || 0);
  row.dataset.securityFunctions = (presentation.securityFunctions || []).join(
    " ",
  );
  row.dataset.environments = environments.names.join(" ");
  row.dataset.environmentSource = environments.source;

  const tags = row.querySelector(".health-row-tags");
  if (!tags) return;
  const tagSignature = JSON.stringify([
    status,
    presentation.role,
    presentation.criticality,
    presentation.securityFunctions,
    presentation.transitiveDependents,
    probeLatencyMs(check),
    check.retained_card,
  ]);
  if (tags.dataset.presentationSignature === tagSignature) return;
  tags.dataset.presentationSignature = tagSignature;
  const original =
    row.dataset.baseTier ||
    tags.querySelector(".health-meta-note")?.textContent ||
    tags.textContent?.trim() ||
    "";
  tags.textContent = "";
  addBadge(
    tags,
    check.retained_card ? `Last ${status} · historical` : status,
    `status-${statusKind}`,
  );
  addBadge(tags, presentation.role, "role");
  if (["critical", "high"].includes(presentation.criticality)) {
    addBadge(tags, presentation.criticality, presentation.criticality);
  }
  for (const securityFunction of presentation.securityFunctions || []) {
    const definition = NIST_CSF_FUNCTIONS.find(
      (item) => item.key === securityFunction,
    );
    addBadge(
      tags,
      `CSF · ${definition?.label || securityFunction}`,
      "security-function",
    );
  }

  const latency = probeLatencyMs(check);
  if (latency != null) addBadge(tags, `${latency} ms`, "metric");

  if (presentation.transitiveDependents > 0) {
    addBadge(tags, `${presentation.transitiveDependents} downstream`, "impact");
  }
  if (original) {
    const note = document.createElement("span");
    note.className = "health-meta-note";
    note.textContent = original;
    tags.appendChild(note);
  }
}

function securityFrameworkReference(rows) {
  const declared = new Set(
    rows.flatMap((row) =>
      String(row.dataset.securityFunctions || "")
        .split(/\s+/)
        .filter(Boolean),
    ),
  );
  const reference = document.createElement("div");
  reference.className = "security-framework-reference";

  const heading = document.createElement("div");
  heading.className = "security-framework-heading";
  const title = document.createElement("strong");
  title.textContent = "NIST Cybersecurity Framework (CSF) 2.0";
  const link = document.createElement("a");
  link.href = "https://doi.org/10.6028/NIST.CSWP.29";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.textContent = "NIST CSWP 29 ↗";
  heading.append(title, link);

  const note = document.createElement("p");
  note.textContent =
    "Six concurrent risk-management functions. Highlighted functions are declared coverage metadata, not proof of control effectiveness, maturity or compliance.";

  const functions = document.createElement("div");
  functions.className = "security-framework-functions";
  for (const definition of NIST_CSF_FUNCTIONS) {
    const item = document.createElement("span");
    item.className = `security-framework-function${declared.has(definition.key) ? " security-framework-function--declared" : ""}`;
    item.textContent = definition.label;
    item.title = definition.description;
    item.dataset.securityFunction = definition.key;
    functions.appendChild(item);
  }

  reference.append(heading, note, functions);
  return reference;
}

function sortRows(rows) {
  return rows.sort(
    (left, right) =>
      (CRITICALITY_WEIGHT[left.dataset.criticality] ?? 9) -
        (CRITICALITY_WEIGHT[right.dataset.criticality] ?? 9) ||
      Number(right.dataset.downstreamCount || 0) -
        Number(left.dataset.downstreamCount || 0) ||
      (left.dataset.serviceName || left.dataset.serviceKey || "").localeCompare(
        right.dataset.serviceName || right.dataset.serviceKey || "",
      ),
  );
}

// Keep retained DOM nodes mounted if their order did not change.
function reconcileChildren(parent, desired) {
  const keep = new Set(desired);
  for (const child of [...parent.children]) {
    if (!keep.has(child)) child.remove();
  }
  for (let index = 0; index < desired.length; index++) {
    if (parent.children[index] !== desired[index]) {
      parent.insertBefore(desired[index], parent.children[index] || null);
    }
  }
}

function serviceGroupSection(definition, rows, existing = null) {
  const issueCount = rows.filter((row) => rowSeverity(row) < 4).length;
  const criticalIssues = rows.filter(
    (row) =>
      ["critical", "high"].includes(row.dataset.criticality || "") &&
      rowSeverity(row) < 4,
  ).length;
  const section = existing || document.createElement("details");
  section.className = "service-group";
  section.dataset.serviceGroup = definition.key;
  if (!existing)
    section.open = disclosureState.resolve(
      definition.key,
      definition.openWhenHealthy || issueCount > 0,
    );

  const heading =
    section.querySelector(":scope > summary") ||
    document.createElement("summary");
  heading.className = "service-group-heading";
  const issueText =
    issueCount > 0
      ? ` · ${issueCount} attention${criticalIssues ? ` · ${criticalIssues} high impact` : ""}`
      : "";
  const headingHtml = `<div><h4>${definition.label}</h4><p>${definition.description}</p></div><span>${rows.length} component${rows.length === 1 ? "" : "s"}${issueText}</span>`;

  if (heading.dataset.signature !== headingHtml) {
    heading.innerHTML = headingHtml;
    heading.dataset.signature = headingHtml;
  }
  const list =
    section.querySelector(":scope > .service-group-list") ||
    document.createElement("ul");
  list.className = "health-checks service-group-list";
  reconcileChildren(list, sortRows(rows));
  if (!existing) section.append(heading);
  if (definition.key === "security-controls") {
    const reference = securityFrameworkReference(rows);
    const old = section.querySelector(":scope > .security-framework-reference");
    if (!old) section.appendChild(reference);
    else if (old.textContent !== reference.textContent)
      old.replaceWith(reference);
  }
  if (!list.parentElement) section.appendChild(list);
  return section;
}

function assignRows(rows, checks, topologyData) {
  const indexes = topologyIndexes(topologyData);
  const analysis = analyzeTopology(topologyData);
  const buckets = new Map(
    [...GROUPS, EXTRA_GROUP].map((group) => [group.key, []]),
  );

  for (const row of rows) {
    const key = row.dataset.serviceKey || "";
    const check = checks?.[key] || {};
    const node = findTopologyNode(row, check, indexes);
    const presentation = node
      ? analysis.get(node.id) || {
          role: "support",
          criticality: "low",
          group: "support",
        }
      : { role: "support", criticality: "low", group: "external" };
    decorateRow(row, presentation, check, node);
    const group =
      GROUPS.find((item) => item.key === presentation.group) || EXTRA_GROUP;
    const riskText = Array.isArray(check?.risk_reasons)
      ? check.risk_reasons.join(" ")
      : "";
    row.dataset.searchText =
      `${row.dataset.baseSearchText || row.dataset.searchText || ""} ${group.label} ${group.description} ${presentation.role} ${presentation.criticality} ${row.dataset.environments} ${(presentation.securityFunctions || []).join(" ")} ${rowStatus(row, check)} ${riskText}`.toLowerCase();
    buckets.get(group.key).push(row);
  }
  return buckets;
}

function overviewCard(label, rows, metricDetail = "") {
  const total = rows.length;
  if (total === 0) return "";
  const operational = rows.filter(rowOutcomeOperational).length;
  const atRisk = rows.filter(
    (row) => row.dataset.semanticStatus === "at-risk",
  ).length;
  const down = rows.filter(
    (row) => row.dataset.semanticStatus === "down",
  ).length;
  const degraded = rows.filter(
    (row) => row.dataset.semanticStatus === "degraded",
  ).length;
  const unknown = rows.filter(
    (row) => row.dataset.semanticStatus === "unknown",
  ).length;
  const retired = rows.filter(
    (row) => row.dataset.semanticStatus === "retired",
  ).length;
  const attention = atRisk + down + degraded + unknown;
  const tone =
    down > 0
      ? "red"
      : attention > 0
        ? "yellow"
        : total > 0
          ? "green"
          : "neutral";
  const details = [
    atRisk > 0 ? `${atRisk} at risk` : "",
    degraded > 0 ? `${degraded} degraded` : "",
    down > 0 ? `${down} down` : "",
    unknown > 0 ? `${unknown} unknown` : "",
    retired > 0 ? `${retired} retired (historical)` : "",
  ].filter(Boolean);
  const footer = [...details, metricDetail].filter(Boolean).join(" · ");
  return `<div class="service-overview-card service-overview-card--${tone}"><span>${label}</span><strong>${operational}/${total} operational</strong><small>${footer || "No active issue"}</small></div>`;
}

function percentMetric(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "";
  return `${Math.round(number * 100)}%`;
}

function platformOverviewDetails(platformMetrics) {
  const summary = platformMetrics?.summary || {};
  const memory = percentMetric(summary.truenas_memory_available_ratio);
  const cpu = percentMetric(summary.truenas_cpu_busy_ratio);
  const core = [
    cpu ? `TrueNAS CPU ${cpu}` : "",
    memory ? `memory ${memory} free` : "",
  ]
    .filter(Boolean)
    .join(" · ");

  const telemetryTotal = Number(summary.telemetry_total);
  const telemetryUp = Number(summary.telemetry_up);
  const telemetry =
    Number.isFinite(telemetryTotal) && telemetryTotal > 0
      ? `${telemetryUp}/${telemetryTotal} telemetry signals up`
      : platformMetrics?.state === "not_configured"
        ? "Prometheus metrics not configured"
        : platformMetrics?.state === "telemetry_unavailable"
          ? "Prometheus telemetry unavailable"
          : "";

  const pfsense = Number(summary.pfsense_metrics_up);
  const security = Number.isFinite(pfsense)
    ? pfsense >= 1
      ? "pfSense metrics online"
      : "pfSense metrics unavailable"
    : "";

  return { core, telemetry, security };
}

function updateOverview(
  buckets,
  platformMetrics = null,
  classificationAvailable = true,
) {
  const target = document.getElementById("service-health-overview");
  if (!target) return;

  if (!classificationAvailable) {
    target.innerHTML =
      '<div class="service-overview-card service-overview-card--neutral">' +
      "<span>Service classification</span>" +
      "<strong>Unavailable</strong>" +
      "<small>Public topology could not be loaded; raw health checks remain visible below.</small>" +
      "</div>";
    return;
  }

  const metrics = platformOverviewDetails(platformMetrics);
  const cards = [
    overviewCard(
      "Critical core",
      buckets.get("core-critical") || [],
      metrics.core,
    ),
    overviewCard("Services", buckets.get("services") || []),
    overviewCard(
      "Security controls",
      buckets.get("security-controls") || [],
      metrics.security,
    ),
    overviewCard("Shared platform", buckets.get("shared-core") || []),
    overviewCard(
      "Observability",
      buckets.get("support") || [],
      metrics.telemetry,
    ),
    overviewCard("Other / optional", buckets.get("external") || []),
  ].filter(Boolean);
  target.innerHTML =
    cards.join("") ||
    '<div class="service-overview-card service-overview-card--neutral"><span>Service health</span><strong>No classified rows</strong><small>No health rows are currently available for the service overview.</small></div>';
}

export async function organizeHealthRows(
  data,
  platformMetrics = null,
  pendingRows = null,
) {
  const list = document.getElementById("health-checks");
  const target = document.getElementById("health-services-groups");
  if (!list || !target) return;
  const rows = pendingRows || [
    ...list.querySelectorAll(":scope > [data-service-filter-target]"),
  ];
  const generation = ++groupRenderGeneration;
  const topologyData = await fetchTopology();
  if (generation !== groupRenderGeneration) return;
  // Capture the current preference after the asynchronous lookup, not before:
  // the user may have toggled a disclosure while the lookup was pending.
  for (const group of target.querySelectorAll("[data-service-group]")) {
    disclosureState.remember(group.dataset.serviceGroup, group);
  }
  const buckets = assignRows(rows, data?.checks || {}, topologyData);
  updateOverview(
    buckets,
    platformMetrics,
    Array.isArray(topologyData?.nodes) && topologyData.nodes.length > 0,
  );
  const existing = new Map(
    [...target.querySelectorAll(":scope > [data-service-group]")].map(
      (section) => [section.dataset.serviceGroup, section],
    ),
  );
  const sections = [];
  for (const definition of [...GROUPS, EXTRA_GROUP]) {
    const groupRows = buckets.get(definition.key) || [];
    if (groupRows.length > 0) {
      sections.push(
        serviceGroupSection(
          definition,
          groupRows,
          existing.get(definition.key),
        ),
      );
    }
  }
  reconcileChildren(target, sections);
}

export async function organizeSickzRows(data, pfsenseKey, pendingRows = null) {
  const list = document.getElementById("sickz-checks");
  if (!list) return;
  const generation = ++sickzRenderGeneration;
  const rows = pendingRows || [
    ...list.querySelectorAll(":scope > [data-service-filter-target]"),
  ];
  const topologyData = await fetchTopology();
  if (generation !== sickzRenderGeneration) return;
  const checks = { ...(data?.checks || {}) };
  if (pfsenseKey) delete checks[pfsenseKey];
  const buckets = assignRows(rows, checks, topologyData);
  const ordered = [];
  for (const definition of [...GROUPS, EXTRA_GROUP]) {
    const groupRows = buckets.get(definition.key) || [];
    ordered.push(...sortRows(groupRows));
  }
  reconcileChildren(list, ordered);
}
