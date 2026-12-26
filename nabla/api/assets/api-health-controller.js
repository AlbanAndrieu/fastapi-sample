import { decorateLocalManagedTunnelWording } from "./api-cloudflare-local-managed.js";
import { decorateCloudflareProbeStatuses } from "./api-cloudflare-probe.js";
import {
  decorateCloudflareTunnelStatuses,
  markHealthBoardsPending,
} from "./api-cloudflare-status.js";
import { decorateDnsStatuses } from "./api-dns-status.js";
import {
  fetchHealthBoard,
  resetHealthBoardRequest,
} from "./api-health-board.js";
import { loadHealth } from "./api-health-core.js";
import { setCloudWanEvidence } from "./api-health-ui-probe-grid.js";
import { decorateHttpProbeStatuses } from "./api-http-probe-status.js";
import { installOwnerLastKnown } from "./api-owner-last-known.js";
import {
  ownerSessionAvailable,
  resetOwnerSessionStatus,
} from "./api-owner-session.js";
import { decorateProbeTelemetry } from "./api-probe-live.js";
import { loadRuntimeTopology } from "./api-runtime.js";
import { installSecurityControlIcons } from "./api-security-control-icons.js";
import { loadSickz } from "./api-sickz.js";
import { loadTrueNas } from "./api-truenas.js";

// Public readonly mode can be visited anonymously: bound frontend polling cost.
const HEALTH_BOARD_IDLE_POLL_MS = 30000;
const HEALTH_BOARD_REFRESHING_POLL_MS = 5000;
// Do not increase outbound diagnostic load when a homelab is unresponsive.
const HEALTH_BOARD_ERROR_BACKOFF_MS = 60000;
const CLOUD_COST_MODE =
  window.location?.hostname?.endsWith(".fastapicloud.dev") === true;
const CLOUD_HEALTH_BOARD_IDLE_POLL_MS = 180000;
const CLOUD_HEALTH_BOARD_REFRESHING_POLL_MS = 15000;
const CLOUD_HEALTH_BOARD_ERROR_BACKOFF_MS = 180000;
let automaticRefreshInFlight = false;
let automaticRefreshTimer = null;

async function logRefreshClick() {
  if (!(await ownerSessionAvailable())) return;
  fetch("/api/health-board/refresh-event", {
    method: "POST",
    cache: "no-store",
    keepalive: true,
    headers: { Accept: "application/json", "Cache-Control": "no-cache" },
  }).catch(() => {
    // Probe results stay authoritative even when telemetry logging fails.
  });
}

async function postCacheReset() {
  return fetch("/api/health-board/cache/reset", {
    method: "POST",
    cache: "no-store",
    headers: { Accept: "application/json", "Cache-Control": "no-cache" },
  });
}

async function purgeHealthCaches(button) {
  const original = button.textContent;
  button.disabled = true;
  button.textContent = "Purging…";
  try {
    if (!(await ownerSessionAvailable())) {
      button.textContent = "🔒 Unlock owner diagnostics first";
      return;
    }
    const response = await postCacheReset();
    if (!response.ok) throw new Error("Cache reset HTTP " + response.status);
    button.textContent = "✓ Cache purged";
    await loadHealthBoards({
      forceRefresh: true,
      includeTechnical: technicalDetailsOpen(),
    });
  } catch {
    button.textContent = "⚠ Purge failed";
  } finally {
    window.setTimeout(() => {
      button.disabled = false;
      button.textContent = original;
    }, 1800);
  }
}

function technicalDetailsOpen() {
  return (
    document.getElementById("runtime-topology")?.open === true ||
    document.getElementById("truenas-probe-dashboard")?.open === true
  );
}

function announceRefreshComplete(snapshot, { forceRefresh, includeTechnical }) {
  window.requestAnimationFrame(() => {
    document.dispatchEvent(
      new CustomEvent("health-board-refreshed", {
        detail: {
          forceRefresh,
          includeTechnical,
          refreshing: snapshot?.refreshing === true,
          state: snapshot?.state || "unknown",
          serviceTotalCount: Array.isArray(snapshot?.homelab?.services)
            ? snapshot.homelab.services.length
            : 0,
          serviceEvidenceCount: Array.isArray(snapshot?.homelab?.services)
            ? snapshot.homelab.services.filter(
                (service) =>
                  ["ok", "warn", "fail"].includes(
                    service?.effective_state || service?.state,
                  ) &&
                  service?.observation_stale !== true &&
                  service?.probe_stale !== true,
              ).length
            : 0,
        },
      }),
    );
  });
}

function loadHealthBoards({
  forceRefresh = false,
  showPending = true,
  includeTechnical = false,
} = {}) {
  if (forceRefresh)
    document.dispatchEvent(new Event("health-board-history-invalidated"));
  resetHealthBoardRequest({ forceRefresh });
  if (showPending) markHealthBoardsPending();
  loadHealth();
  loadSickz();
  // Core drill-down is a visible section (not a <details> element).
  // Even when the optional topology/fanout drawers are closed, render the
  // already fetched OWNER snapshot and replace the locked placeholder.
  // fetchHomelabHealth shares fetchHealthBoard(), so this is zero extra
  // provider probes and does not change the Cloud refresh cadence.
  const trueNasPanel = document.getElementById("truenas-platform");
  if (trueNasPanel && !trueNasPanel.hidden) loadTrueNas();
  if (includeTechnical) loadRuntimeTopology();
  return fetchHealthBoard()
    .then((snapshot) => {
      decorateCloudflareTunnelStatuses(
        snapshot.sickz,
        snapshot?.healthz?.checks?.cloudflare,
        snapshot?.homelab?.cloudflare,
      );
      decorateCloudflareProbeStatuses(snapshot.sickz);
      decorateLocalManagedTunnelWording(snapshot?.homelab?.cloudflare);
      decorateProbeTelemetry(snapshot);
      setCloudWanEvidence(snapshot);
      decorateDnsStatuses(snapshot);
      decorateHttpProbeStatuses(snapshot);
      announceRefreshComplete(snapshot, { forceRefresh, includeTechnical });
      return snapshot;
    })
    .catch((error) =>
      // Réplica neuf : relire à la cadence « refreshing » (15 s Cloud), pas
      // après le délai d'erreur (180 s Cloud) qui laissait le panneau vide.
      error?.code === "board_pending"
        ? { state: "pending", refreshing: true }
        : null,
    );
}

function nextRefreshDelay(snapshot) {
  if (snapshot == null)
    return CLOUD_COST_MODE
      ? CLOUD_HEALTH_BOARD_ERROR_BACKOFF_MS
      : HEALTH_BOARD_ERROR_BACKOFF_MS;
  if (snapshot.refreshing === true)
    return CLOUD_COST_MODE
      ? CLOUD_HEALTH_BOARD_REFRESHING_POLL_MS
      : HEALTH_BOARD_REFRESHING_POLL_MS;
  return CLOUD_COST_MODE
    ? CLOUD_HEALTH_BOARD_IDLE_POLL_MS
    : HEALTH_BOARD_IDLE_POLL_MS;
}

function scheduleAutomaticRefresh(
  delayMs = CLOUD_COST_MODE
    ? CLOUD_HEALTH_BOARD_IDLE_POLL_MS
    : HEALTH_BOARD_IDLE_POLL_MS,
) {
  if (automaticRefreshTimer) window.clearTimeout(automaticRefreshTimer);
  automaticRefreshTimer = window.setTimeout(async () => {
    if (document.hidden || automaticRefreshInFlight) {
      scheduleAutomaticRefresh();
      return;
    }
    automaticRefreshInFlight = true;
    // Relire /api/ui/session : le serveur y renouvelle le cookie OWNER d'une page active.
    resetOwnerSessionStatus();
    const snapshot = await loadHealthBoards({ showPending: false });
    automaticRefreshInFlight = false;
    scheduleAutomaticRefresh(nextRefreshDelay(snapshot));
  }, delayMs);
}

function installTechnicalDetailRefresh() {
  const runtime = document.getElementById("runtime-topology");
  runtime?.addEventListener("toggle", () => {
    if (runtime.open) loadRuntimeTopology();
  });

  const fanout = document.getElementById("truenas-probe-dashboard");
  fanout?.addEventListener("toggle", () => {
    if (fanout.open) loadTrueNas();
  });
}

async function installAutomaticRefresh(initialLoad) {
  // Explicit OWNER diagnostics still refresh, at a reduced Cloud cadence.
  // A public read-only visitor must not keep a scale-to-zero replica awake.
  if (CLOUD_COST_MODE) {
    try {
      if (!(await ownerSessionAvailable())) return;
    } catch {
      return;
    }
  }
  scheduleAutomaticRefresh(nextRefreshDelay(await initialLoad));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden || automaticRefreshInFlight) return;
    scheduleAutomaticRefresh(0);
  });
}

export function installHealthBoardController() {
  document.querySelectorAll(".health-cache-reset").forEach((button) => {
    button.textContent = "⌫ Purge probe cache";
    button.setAttribute(
      "aria-label",
      "Purge provider health caches and circuit breakers",
    );
    button.addEventListener("click", () => purgeHealthCaches(button));
  });

  document.querySelectorAll(".health-refresh").forEach((button) => {
    button.textContent = "↻ Refresh evidence";
    button.setAttribute("aria-label", "Refresh health and probe evidence");
    button.addEventListener("click", () => {
      logRefreshClick();
      loadHealthBoards({
        forceRefresh: true,
        includeTechnical: technicalDetailsOpen(),
      });
    });
  });

  installSecurityControlIcons();
  installTechnicalDetailRefresh();
  // Technical LAN drill-downs are lazy: the Cloud landing page must not
  // eagerly fetch TrueNAS runtime/topology while the drawer is closed.
  const initialLoad = loadHealthBoards({
    includeTechnical: technicalDetailsOpen(),
  });
  // History is fetched once, only after OWNER verification. It is never
  // persisted in browser storage or mistaken for a current probe.
  void installOwnerLastKnown();
  void installAutomaticRefresh(initialLoad);
}
