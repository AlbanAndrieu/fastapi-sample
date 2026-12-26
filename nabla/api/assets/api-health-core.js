import { fetchHealthBoard } from "./api-health-board.js";
import {
  dependencyHealthClass,
  mergeHomelabEvidence,
} from "./api-health-dependency.js";
import {
  detailText,
  isExpectedSentryDebugFailure,
} from "./api-health-detail.js";
import { showFetchError } from "./api-health-fetch-error.js";
import { includeObservedGarageChecks } from "./api-health-garage.js";
import {
  escapeText,
  httpStatusIsSuccess2xx,
  lockHtml,
  rowIcon,
  tunnelHref,
} from "./api-health-ui.js";
import { isRetiredCheck, scopeClass } from "./api-retired-check.js";
import { organizeHealthRows } from "./api-service-groups.js";
import { expectedAnonymousAuth } from "./api-service-http-auth.js";
import {
  createServiceInventory,
  healthRowsSignature,
} from "./api-service-inventory.js";

let lastHealthRowsSignature = null;
const serviceInventory = createServiceInventory();
let inventoryListeners = false;
let renderGeneration = 0;

const LABELS = {
  redis: "Redis",
  postgres: "PostgreSQL",
  supabase: "Supabase",
  openstack_me: "OVH / OpenStack API",
  tavily: "Tavily Search",
  appwrite: "Appwrite",
  keycloak: "Keycloak · OIDC discovery",
  unleash: "Unleash",
  sentry: "Sentry",
  logfire: "Pydantic Logfire",
  datadog: "Datadog Agent",
  pyroscope: "Pyroscope",
  litellm: "LiteLLM proxy",
  cloudflare: "Cloudflare Tunnels",
  pfsense: "pfSense API",
  truenas_api: "TrueNAS API",
  albandrieu_twofactor: "twofactor-auth",
  albandrieu_nexus: "nexus",
  albandrieu_keycloak_ui: "keycloak",
  albandrieu_homarr: "homarr",
  albandrieu_plumber_api: "plumber-api",
  albandrieu_reactive_resume: "reactive-resume",
  albandrieu_vaultwarden: "vaultwarden-albandrieu",
  albandrieu_truenas: "TrueNAS HTTPS",
};

export const MANDATORY = new Set([
  "postgres",
  "redis",
  "supabase",
  "albandrieu_twofactor",
  "albandrieu_nexus",
  "albandrieu_keycloak_ui",
  "albandrieu_homarr",
  "albandrieu_plumber_api",
  "albandrieu_reactive_resume",
  "albandrieu_vaultwarden",
  "albandrieu_truenas",
]);

function healthRowTitleHtml(check, key) {
  let rowTitle = "";
  if (key === "keycloak") rowTitle = LABELS[key];
  else if (check.name != null && String(check.name).trim())
    rowTitle = String(check.name).trim();
  else if (check.display_label != null) rowTitle = String(check.display_label);
  else if (LABELS[key]) rowTitle = LABELS[key];
  else rowTitle = key;
  const hrefRaw = tunnelHref(check);
  const lock = lockHtml(check.tls_trusted, hrefRaw);
  const inner =
    hrefRaw.length > 0
      ? `<a class="sickz-target-link" target="_blank" rel="noopener noreferrer" href="${escapeText(hrefRaw)}">${escapeText(rowTitle)}</a>`
      : `<span>${escapeText(rowTitle)}</span>`;
  return `<div class="health-row-name health-row-name--sickz">${lock}${inner}</div>`;
}

function postureAtRisk(check) {
  const state = String(check?.risk_state || check?.exposure?.risk_state || "")
    .trim()
    .toLowerCase();
  return state === "at_risk" || state === "at-risk";
}

function classify(key, check) {
  if (scopeClass(key, check)) return scopeClass(key, check);
  if (key === "cloudflare") {
    if (check.skipped === true) return "gray";
    if (check.api_reachable === true && check.status_confirmed === true) {
      return check.state === "warn" ? "yellow" : "green";
    }
    // Cloudflare control-plane uncertainty is not a provider outage. Keep the
    // Card neutral/unknown and disable API-derived policy controls elsewhere.
    return "gray";
  }
  if (check.skipped === true) return "yellow";
  if (
    key === "pfsense" &&
    (check?.state === "warn" ||
      check?.api_authenticated === false ||
      check?.ingress_policy?.state === "possible_ingress_policy_block")
  )
    return "yellow";
  if (isExpectedSentryDebugFailure(key, check)) return "green";
  const protectedHttp = expectedAnonymousAuth(key, check);
  if (protectedHttp) {
    // A 401/403 challenge is transport evidence only; never mask confirmed
    // dependency or runtime outages, and never override exposure policy.
    if (
      String(check.runtime_state || "").toUpperCase() === "STOPPED" ||
      (check.dependency_state === "fail" &&
        Array.isArray(check.blocked_by) &&
        check.blocked_by.length > 0)
    ) {
      return "red";
    }
    return postureAtRisk(check) ? "yellow" : "blue";
  }
  const dependencyClass = dependencyHealthClass(check);
  if (dependencyClass) {
    if (dependencyClass === "green" && postureAtRisk(check)) return "yellow";
    return dependencyClass;
  }
  if (postureAtRisk(check)) return "yellow";
  if (check.reachable === true) {
    if (key === "truenas_api") return "green";
    if (!httpStatusIsSuccess2xx(check.http_status)) return "blue";
    return "green";
  }
  if (check.reachable === false) return "red";
  return "gray";
}

function mandatoryFailed(key, check) {
  if (!MANDATORY.has(key)) return false;
  if (check.skipped === true) return false;
  if (check.effective_state) return check.effective_state === "fail";
  return check.reachable === false;
}

function sortKeys(keys) {
  const first = [
    "postgres",
    "redis",
    "supabase",
    "albandrieu_twofactor",
    "albandrieu_nexus",
    "albandrieu_keycloak_ui",
    "albandrieu_homarr",
    "albandrieu_plumber_api",
    "albandrieu_reactive_resume",
    "albandrieu_vaultwarden",
    "albandrieu_truenas",
    "truenas_api",
    "cloudflare",
    "pfsense",
    "litellm",
    "sentry",
    "logfire",
  ];
  const rest = keys.filter((key) => first.indexOf(key) === -1).sort();
  return first.filter((key) => keys.indexOf(key) !== -1).concat(rest);
}

function computeOverall(data) {
  const checks = data.checks || {};
  let anyYellow = false;
  let anyOptionalRed = false;
  let anyBlue = false;
  for (const key of Object.keys(checks)) {
    const check = checks[key];
    if (mandatoryFailed(key, check)) {
      return {
        cls: "red",
        text: "A required health check failed. Review service outcomes and critical core components below to determine impact and likely cause.",
      };
    }
    const classification = classify(key, check);
    if (classification === "yellow") anyYellow = true;
    if (classification === "red" && !MANDATORY.has(key)) anyOptionalRed = true;
    if (classification === "blue") anyBlue = true;
  }
  const status = data.status;
  if (status && status !== "healthy") {
    anyYellow = true;
    const critical =
      status === "health_fetch_failed" ||
      status === "health_endpoint_non_200" ||
      status === "health_invalid_json" ||
      status === "health_unexpected_shape";
    if (critical) {
      return {
        cls: "red",
        text: `Base /health check failed (${status}).${data.error ? ` ${data.error}` : ""}`,
      };
    }
  }
  if (anyOptionalRed) {
    return {
      cls: "yellow",
      text: "One or more probed services or integrations need attention. Review the service and platform summaries below for impact.",
    };
  }
  if (anyBlue) {
    return {
      cls: "blue",
      text: "A service responded over HTTP but returned a status outside 2xx (e.g. 400, 502, 530); see rows for codes.",
    };
  }
  if (anyYellow) {
    return {
      cls: "yellow",
      text: "Attention required",
    };
  }
  return {
    cls: "green",
    text: "All currently probed health checks are healthy.",
  };
}

function renderSnapshotFreshness(snapshot) {
  const element = document.getElementById("health-board-freshness");
  if (!element) return;

  const state = String(snapshot?.state || "unknown");
  const age = Number(snapshot?.age_seconds);
  const generatedAt = snapshot?.generated_at;
  const refreshing = snapshot?.refreshing === true;
  const parts = [];

  if (state === "fresh") parts.push("● fresh snapshot");
  else if (state === "stale") parts.push("◐ cached snapshot");
  else parts.push(`◌ ${state} snapshot`);

  if (Number.isFinite(age)) parts.push(`${Math.round(age)}s old`);
  if (generatedAt) parts.push(`generated ${String(generatedAt)}`);
  if (refreshing) parts.push("refresh in progress");
  if (snapshot?.error)
    parts.push(`last refresh error: ${String(snapshot.error)}`);

  element.textContent = parts.join(" · ");
}

function render(data, platformMetrics = null) {
  const summaryEl = document.getElementById("health-summary");
  const summaryText = document.getElementById("health-summary-text");
  const summaryLed = document.getElementById("health-summary-led");
  const errEl = document.getElementById("health-fetch-error");
  errEl.hidden = true;
  errEl.textContent = "";
  const overall = computeOverall(data);
  summaryEl.className = `health-summary health-summary--${overall.cls}`;
  summaryLed.className = `health-led health-led--${overall.cls}`;
  summaryText.textContent = overall.text;
  const checks = data.checks || {};
  const signature = healthRowsSignature(checks);
  if (signature === lastHealthRowsSignature) return;
  lastHealthRowsSignature = signature;
  const keys = sortKeys(Object.keys(checks)).filter(
    (key) => key !== "truenas_api",
  );
  const previous = new Map(
    [
      ...document.querySelectorAll(
        "#health-services-groups [data-service-key], #health-checks [data-service-key]",
      ),
    ].map((row) => [row.dataset.serviceKey, row]),
  );
  const rows = keys.map((key) => {
    const check = checks[key];
    const rowSignature = healthRowsSignature({ [key]: check });
    const retained = previous.get(key);
    if (retained?.dataset.coreSignature === rowSignature) return retained;
    const tier = isRetiredCheck(key, check)
      ? "Historical · retired (not monitored)"
      : MANDATORY.has(key)
        ? key.indexOf("albandrieu_") === 0
          ? "Required infra (albandrieu.com)"
          : "Required health check"
        : "Optional health check";
    const cls = classify(key, check);
    const item = retained || document.createElement("li");
    item.classList.add("health-row");
    item.classList.toggle("health-row--retired", cls === "pink");
    item.dataset.retainedCard = String(check.retained_card === true);
    item.dataset.serviceFilterTarget = "";
    item.dataset.serviceKey = key;
    item.dataset.coreSignature = rowSignature;
    item.dataset.baseTier = tier;
    item.dataset.serviceName = String(
      (key === "keycloak" ? LABELS[key] : null) ||
        check.name ||
        check.display_label ||
        LABELS[key] ||
        key,
    );
    item.dataset.serviceUrl = tunnelHref(check);
    item.dataset.searchText = [
      key,
      item.dataset.serviceName,
      item.dataset.serviceUrl,
      detailText(key, check),
      tier,
    ]
      .join(" ")
      .toLowerCase();
    const freshItem = document.createElement("li");
    freshItem.innerHTML =
      rowIcon(check, key, cls) +
      `<span class="health-row-led-wrap"><span class="health-led health-led--${cls}" title="${cls}"></span></span>` +
      '<div class="health-row-main">' +
      `<div class="health-row-primary health-row-primary--${cls}">` +
      healthRowTitleHtml(check, key) +
      `<div class="health-row-detail">${escapeText(detailText(key, check))}</div></div>` +
      `<div class="health-row-tags">${tier}</div>` +
      "</div>";
    if (retained) {
      // Keep mounted cards, probes, drawers and telemetry: patch only the core
      // HTML owned by this renderer, not child nodes owned by decorators.
      const current = item.querySelector(".health-row-primary");
      const next = freshItem.querySelector(".health-row-primary");
      const oldLed = item.querySelector(".health-row-led-wrap");
      const newLed = freshItem.querySelector(".health-row-led-wrap");
      if (oldLed && newLed) oldLed.replaceWith(newLed);
      if (current && next) {
        for (const selector of [".health-row-name", ".health-row-detail"]) {
          const old = current.querySelector(selector);
          const replacement = next.querySelector(selector);
          if (old && replacement && old.outerHTML !== replacement.outerHTML)
            old.replaceWith(replacement);
        }
        for (const name of [...current.classList]) {
          if (name.startsWith("health-row-primary--"))
            current.classList.remove(name);
        }
        current.classList.add(`health-row-primary--${cls}`);
      }
    } else item.append(...freshItem.children);
    item.dataset.baseSearchText = item.dataset.searchText;
    return item;
  });
  organizeHealthRows(data, platformMetrics, rows);
}

export function loadHealth() {
  if (!inventoryListeners) {
    inventoryListeners = true;
    document.addEventListener("health-board-history-invalidated", () =>
      serviceInventory.clear(),
    );
    document.addEventListener("owner-session-changed", (event) => {
      if (event.detail?.authenticated !== true) serviceInventory.clear();
    });
  }
  const generation = ++renderGeneration;
  return fetchHealthBoard()
    .then((snapshot) => {
      if (generation !== renderGeneration) return;
      renderSnapshotFreshness(snapshot);
      const data = snapshot.healthz;
      if (!data) throw new Error("health snapshot is missing /healthz data");
      const homelab = snapshot.homelab;
      const merged = homelab ? mergeHomelabEvidence(data, homelab) : data;
      const visible = homelab
        ? includeObservedGarageChecks(merged, homelab, snapshot.state)
        : merged;
      render(
        serviceInventory.reconcile(visible, snapshot),
        snapshot.platform_metrics,
      );
    })
    .catch((error) => {
      if (generation !== renderGeneration) return;
      if (error?.code === "owner_session_required") serviceInventory.clear();
      showFetchError(String(error.message || error), () => {
        lastHealthRowsSignature = null;
      });
    });
}
