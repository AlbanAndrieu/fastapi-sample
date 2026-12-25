import { installCrowdsecDecisions } from "./api-crowdsec-decisions.js";
import { escapeText } from "./api-health-ui.js";
import { fetchHomelabHealth } from "./api-homelab-health.js";

let lastRenderedSnapshot = null;
let lastPipelineHtml = "";

function stageClass(stage) {
  if (stage?.state === "ok") return "ok";
  if (stage?.state === "warn") return "warn";
  if (stage?.state === "fail") return "fail";
  if (stage?.state === "expected") return "expected";
  return "blocked";
}

function stageIcon(stage) {
  if (stage?.state === "ok") return "●";
  if (stage?.state === "warn") return "⚠";
  if (stage?.state === "fail") return "💀";
  if (stage?.state === "expected") return "◆";
  return "⊘";
}

function stageTime(stage) {
  return stage?.elapsed_ms != null ? `${stage.elapsed_ms} ms` : "—";
}

const STAGE_PROTOCOLS = {
  dns: "DNS",
  socket: "TCP",
  tcp: "TCP",
  tls: "TLS",
  http: "HTTP",
  https: "HTTPS",
  api: "API",
  websocket: "WebSocket",
  pfsense_wan_ingress: "WAN route",
};

function stageStateLabel(stage) {
  return (
    { ok: "Pass", warn: "Warning", fail: "Failed", expected: "Expected" }[
      stage?.state
    ] || "Unconfirmed"
  );
}

function renderStage(stage) {
  const cls = stageClass(stage);
  const detail =
    stage?.id === "tls" &&
    stage?.failure_stage === "tls_handshake" &&
    /timed out/i.test(String(stage?.detail || ""))
      ? `${stage.detail} · TCP connected, but no TLS ServerHello completed within the bounded timeout; investigate pfSense/HAProxy/Snort or client-path differences, not appliance liveness alone.`
      : stage?.detail || "";
  const protocol = STAGE_PROTOCOLS[stage?.id] || "Check";
  return (
    `<div class="truenas-stage truenas-stage--${cls}" title="${escapeText(detail)}">` +
    `<span class="truenas-stage-protocol">${escapeText(protocol)}</span>` +
    `<span class="truenas-stage-icon" aria-hidden="true">${stageIcon(stage)}</span>` +
    `<span class="truenas-stage-label">${escapeText(stage?.label || stage?.id || "stage")}</span>` +
    `<span class="truenas-stage-outcome">${stageStateLabel(stage)}</span>` +
    `<span class="truenas-stage-time">${escapeText(stageTime(stage))}</span>` +
    `<span class="truenas-stage-detail">${escapeText(detail)}</span>` +
    `</div>`
  );
}

function renderConnector(left, right) {
  const failed = left?.state === "fail" || right?.state === "fail";
  const settled = (stage) => ["ok", "expected"].includes(stage?.state);
  const uncertain = !failed && (!settled(left) || !settled(right));
  const tone = failed ? "broken" : uncertain ? "unknown" : "ok";
  return `<div class="truenas-connector truenas-connector--${tone}" aria-hidden="true"></div>`;
}

function targetText(truenas) {
  const diagnostics = truenas?.diagnostics;
  const configuredTarget =
    diagnostics?.target || truenas?.public?.url || "TrueNAS";
  if (diagnostics?.path_mode === "pfsense_retired") {
    return "https://truenas.albandrieu.com/ · Cloudflare Tunnel + Access :443 · WAN :7000 retired (Freebox edge, Traefik ingress) · API observed from the TrueNAS LAN runtime only";
  }
  if (diagnostics?.path_mode === "direct_lan") {
    return `${configuredTarget} · TrueNAS HTTPS listener + TrueNAS API (WebSocket /api/current) · direct LAN`;
  }
  const wan = diagnostics?.wan;
  if (!wan?.ipv4)
    return `${configuredTarget} · TrueNAS HTTPS listener + TrueNAS API (WebSocket /api/current)`;
  const provider = wan?.provider ? ` · ${wan.provider}` : "";
  const addressKind = wan?.static ? " static IPv4" : " IPv4";
  return `${configuredTarget} · public API path via pfSense/HAProxy · ${wan.ipv4}${provider}${addressKind}`;
}

function filterIcon(filter) {
  if (filter?.state === "blocked") return "💀";
  if (filter?.state === "running" || filter?.state === "clear") return "●";
  if (filter?.state === "in_path" || filter?.state === "observed") return "◐";
  if (filter?.state === "stopped") return "○";
  return "?";
}

function ingressPolicyStage(data, measuredStages) {
  const block = data?.pfsense?.dns?.ingress_block;
  const filters = data?.pfsense?.dns?.security_filters;
  const tcp = measuredStages.find((stage) => stage?.id === "socket");
  const filterRows = Array.isArray(filters) ? filters : [];
  const details = filterRows.map((filter) => {
    const label = filter?.label || filter?.id || "filter";
    const state = filter?.state || "unknown";
    return `${filterIcon(filter)} ${label} ${state}`;
  });

  let state = "blocked";
  const tcpOk = tcp?.state === "ok";
  const tcpFailed = tcp?.state === "fail";
  const postureConfirmed = block?.state === "clear";
  // FastAPI Cloud must not reach the pfSense REST API (WAN 10443 blocked).
  const postureByDesign =
    data?.pfsense?.dns?.authenticated_probes_enabled === false;
  if (block?.state === "blocked" || tcpFailed) state = "fail";
  else if (tcpOk && postureConfirmed) state = "ok";
  else if (tcpOk && postureByDesign) state = "expected";
  else if (tcpOk) state = "warn";

  const pathEvidence = tcpOk
    ? "WAN :7000 data path reached pfSense/HAProxy"
    : tcpFailed
      ? "WAN :7000 data path failed before TrueNAS"
      : "WAN :7000 data path unconfirmed";
  const postureEvidence = postureConfirmed
    ? "pfSense security posture confirmed"
    : postureByDesign
      ? "pfSense security posture not observed by design: authenticated pfSense API probes are disabled on this runtime and WAN 10443 stays blocked from FastAPI Cloud"
      : "pfSense security posture unconfirmed";
  return {
    id: "pfsense_wan_ingress",
    label: "WAN :7000 via pfSense/HAProxy",
    state,
    detail: [pathEvidence, postureEvidence, ...details]
      .filter(Boolean)
      .join(" · "),
  };
}

function trafficStages(data, stages) {
  const pathMode = data?.truenas?.diagnostics?.path_mode;
  if (pathMode === "direct_lan" || pathMode === "pfsense_retired")
    return stages;

  const output = [];
  let inserted = false;
  for (const stage of stages) {
    output.push(stage);
    if (!inserted && stage?.id === "dns") {
      output.push(ingressPolicyStage(data, stages));
      inserted = true;
    }
  }
  if (!inserted) output.unshift(ingressPolicyStage(data, stages));
  return output;
}

function ensureIngressBlock(target) {
  let container = document.getElementById("truenas-ingress-block");
  if (container || !target) return container;
  container = document.createElement("details");
  container.id = "truenas-ingress-block";
  container.className = "truenas-ingress-block";
  target.insertAdjacentElement("afterend", container);
  return container;
}

function endpointText(endpoint) {
  if (!endpoint?.ip) return endpoint?.role || "unknown endpoint";
  const port = endpoint?.port != null ? `:${endpoint.port}` : "";
  const role = endpoint?.role ? ` (${endpoint.role})` : "";
  return `${endpoint.ip}${port}${role}`;
}

function telemetryTiming(block) {
  const values = [];
  if (block?.error_kind) values.push(block.error_kind);
  if (block?.failure_stage) values.push(`stage ${block.failure_stage}`);
  if (block?.attempts != null)
    values.push(`${block.attempts} attempt${block.attempts === 1 ? "" : "s"}`);
  if (block?.elapsed_ms != null) values.push(`${block.elapsed_ms} ms`);
  if (block?.last_success_at)
    values.push(`last success ${block.last_success_at}`);
  return values.join(" · ");
}

function renderIngressBlock(data, target) {
  const container = ensureIngressBlock(target);
  if (!container) return;
  const block = data?.pfsense?.dns?.ingress_block;
  const controlPath = block?.control_path;
  const wasOpen = container.open === true;
  if (
    ["direct_lan", "pfsense_retired"].includes(
      data?.truenas?.diagnostics?.path_mode,
    )
  ) {
    container.hidden = true;
    container.innerHTML = "";
    container.className = "truenas-ingress-block";
    return;
  }

  if (block?.state === "telemetry_unavailable") {
    const evidence = escapeText(block?.evidence || "snort2c cannot be queried");
    const timing = escapeText(telemetryTiming(block));
    const path = escapeText(controlPath?.mode || "unknown");
    const independence =
      controlPath?.blind_spot === true
        ? "shared WAN · not independent"
        : "independent or application-level failure";
    container.className =
      "truenas-ingress-block truenas-ingress-block--warning";
    container.hidden = false;
    container.dataset.disclosureInitialized = "true";
    container.open = wasOpen;
    container.innerHTML =
      "<summary><strong>⚠ pfSense security telemetry temporarily unavailable</strong></summary>" +
      '<div class="truenas-ingress-detail">' +
      `<span>${evidence}</span>` +
      (timing ? `<span>${timing}</span>` : "") +
      `<span>Control path: ${path} · ${escapeText(independence)}</span>` +
      "</div>";
    return;
  }

  if (block?.state === "telemetry_stale") {
    const evidence = escapeText(
      block?.evidence || "Last-known-good snort2c table retained",
    );
    const timing = escapeText(telemetryTiming(block));
    const match =
      block?.last_known_match === true
        ? "Observed egress was present in the stale table; current attribution is withheld."
        : "No current clear/blocked verdict is emitted from stale data.";
    container.className =
      "truenas-ingress-block truenas-ingress-block--warning";
    container.hidden = false;
    container.dataset.disclosureInitialized = "true";
    container.open = wasOpen;
    container.innerHTML =
      "<summary><strong>⚠ Snort telemetry stale · last-known-good table retained</strong></summary>" +
      '<div class="truenas-ingress-detail">' +
      `<span>${evidence}</span>` +
      (timing ? `<span>${timing}</span>` : "") +
      `<span>${escapeText(match)}</span>` +
      "</div>";
    return;
  }

  if (block?.state === "attribution_unavailable") {
    container.className =
      "truenas-ingress-block truenas-ingress-block--warning";
    container.hidden = false;
    container.dataset.disclosureInitialized = "true";
    container.open = wasOpen;
    container.innerHTML =
      "<summary><strong>⚠ Snort telemetry available · egress attribution unavailable</strong></summary>" +
      '<div class="truenas-ingress-detail">' +
      `<span>${escapeText(block?.evidence || "Runtime public egress IP was not observed")}</span>` +
      "</div>";
    return;
  }

  if (block?.state !== "blocked") {
    container.hidden = true;
    container.innerHTML = "";
    container.className = "truenas-ingress-block";
    return;
  }

  const engine = escapeText(block?.engine || "filter");
  const firewall = escapeText(block?.firewall || "firewall");
  const mechanism = escapeText(block?.mechanism || "filter table");
  const source = escapeText(endpointText(block?.source));
  const destination = escapeText(endpointText(block?.destination));
  const evidence = escapeText(block?.evidence || "");
  container.className = "truenas-ingress-block";
  container.hidden = false;
  if (container.dataset.disclosureInitialized !== "true") container.open = true;
  container.dataset.disclosureInitialized = "true";
  container.innerHTML =
    `<summary><strong>💀 Ingress blocked by ${engine} → ${firewall}</strong></summary>` +
    '<div class="truenas-ingress-detail">' +
    `<span>${source} → ${destination}</span>` +
    `<span>Evidence: ${mechanism} · ${evidence}</span>` +
    "</div>";
}

function apiFailureState(api) {
  const stale = api?.stale === true ? " · stale last-good available" : "";
  if (api?.stage === "source_allowlist")
    return `source IP blocked by TrueNAS allowlist${stale}`;
  if (api?.stage === "access_denied")
    return `TrueNAS API access denied after connection${stale}`;
  if (api?.stage === "connection_reset") return `API connection reset${stale}`;
  if (api?.stage === "tls_handshake_timeout")
    return `TLS handshake timeout${stale}`;
  if (api?.stage === "api_call_timeout") {
    const method = api?.method ? ` · ${api.method}` : "";
    return `API call timeout${method}${stale}`;
  }
  if (api?.stage === "connect_timeout") return `API connect timeout${stale}`;
  if (api?.stage === "tls_error") return `TLS error${stale}`;
  return null;
}

function probeTarget(row, scope) {
  if (scope === "internal") {
    return row?.host && row?.port != null
      ? `${row.host}:${row.port}`
      : "internal target unavailable";
  }
  return row?.url || "public target unavailable";
}

function probeSeverity(row) {
  if (row?.timed_out === true) return 0;
  if (row?.state === "fail") return 1;
  if (row?.state === "warn") return 2;
  return 3;
}

function probeRows(data) {
  const internal = Array.isArray(data?.internal_services)
    ? data.internal_services.map((row) => ({ ...row, probe_scope: "internal" }))
    : [];
  const publicRows = Array.isArray(data?.public_probe_results)
    ? data.public_probe_results.map((row) => ({
        ...row,
        probe_scope: "public",
      }))
    : [];
  return [...internal, ...publicRows].sort((left, right) => {
    const severity = probeSeverity(left) - probeSeverity(right);
    if (severity !== 0) return severity;
    return Number(right?.latency_ms || 0) - Number(left?.latency_ms || 0);
  });
}

function probeFreshnessText(data) {
  const cache = data?.probe_cache || {};
  const source = cache.source;
  const age = Number(cache.age_seconds);
  const checkedAt = data?.checked_at;
  const parts = [];

  if (source === "origin") parts.push("🟢 probes from origin");
  else if (source === "memory") parts.push("🧊 probes from memory cache");
  else parts.push("◌ probe source unknown");

  if (Number.isFinite(age)) parts.push(`${Math.round(age)}s old`);
  if (checkedAt) parts.push(`checked ${String(checkedAt)}`);
  if (cache.stale === true) parts.push("stale");
  return parts.join(" · ");
}

function renderProbeFanout(data) {
  const summary = document.getElementById("truenas-probe-summary");
  const detailsSummary = document.getElementById(
    "truenas-probe-details-summary",
  );
  const list = document.getElementById("truenas-probe-list");
  if (!summary || !detailsSummary || !list) return;

  const probeSummary = data?.probe_summary || {};
  const internal = probeSummary.internal || {};
  const publicSummary = probeSummary.public || {};
  const rows = probeRows(data);
  const catalogCount = probeSummary.catalog_service_count;

  const internalEnabled =
    data?.internal_probes_enabled ?? internal.enabled ?? false;
  const internalEligible = internal.eligible ?? internal.scheduled ?? "?";
  const internalSampled = internal.sampled ?? internal.scheduled ?? 0;
  const publicEligible =
    publicSummary.eligible ?? publicSummary.scheduled ?? "?";
  const publicSampled = publicSummary.sampled ?? publicSummary.scheduled ?? 0;
  const internalEvidence = internal.evidence || {};
  const publicEvidence = publicSummary.evidence || {};
  const internalCoverage =
    internalEvidence.known != null
      ? ` · evidence ${internalEvidence.known}/${internalEligible} (${internalEvidence.fresh ?? 0} fresh · ${internalEvidence.cached ?? 0} cached)`
      : "";
  const publicCoverage =
    publicEvidence.known != null
      ? ` · evidence ${publicEvidence.known}/${publicEligible} (${publicEvidence.fresh ?? 0} fresh · ${publicEvidence.cached ?? 0} cached)`
      : "";
  const internalText =
    internalEnabled === false
      ? `⏸ LAN probes disabled · 0/${internalEligible} sampled`
      : `● LAN probes enabled · ${internalSampled}/${internalEligible} sampled · ${internal.completed ?? 0} completed · ${internal.timed_out ?? 0} deadline${internalCoverage}`;
  const publicText = `🌐 public probes · ${publicSampled}/${publicEligible} sampled · ${publicSummary.completed ?? 0} completed · ${publicSummary.timed_out ?? 0} deadline${publicCoverage}`;
  const budget =
    internal.budget_seconds ?? publicSummary.budget_seconds ?? "unknown";
  const concurrency =
    internal.max_concurrency ?? publicSummary.max_concurrency ?? "unknown";
  const catalog =
    catalogCount != null ? `declared service catalog ${catalogCount} · ` : "";
  const pathMode = data?.truenas?.diagnostics?.path_mode;
  const connectTarget = data?.truenas?.diagnostics?.connect_target;
  const retiredWan = pathMode === "pfsense_retired";
  const runtimeMode =
    pathMode === "direct_lan"
      ? `🏠 direct LAN${connectTarget ? ` · ${connectTarget}` : ""}`
      : retiredWan
        ? "◆ WAN :7000 retired · Freebox edge + Traefik ingress"
        : `☁ WAN pfSense/HAProxy${connectTarget ? ` · ${connectTarget}` : ""}`;
  const verifySsl = data?.truenas?.verify_ssl;
  const tlsMode =
    verifySsl === true
      ? "🔐 TLS verify on"
      : verifySsl === false
        ? "⚠ TLS verify off"
        : "🔐 TLS verify unknown";
  const api = data?.truenas?.api || {};
  const appInventoryCount = Array.isArray(api?.apps) ? api.apps.length : null;
  const appInventory =
    appInventoryCount != null
      ? ` · TrueNAS app inventory ${appInventoryCount}`
      : "";
  const apiMode =
    api.reachable === true
      ? `🔌 TrueNAS API healthy${api.version ? ` · ${api.version}` : ""}${appInventory}`
      : api.reachable === false
        ? `⚠ TrueNAS API ${api.stage || "unreachable"}`
        : "◌ TrueNAS API not measured";
  const https = data?.truenas?.public || {};
  const httpsMode =
    https.reachable === true
      ? `🔒 hostname HTTPS HTTP ${https.http_status ?? "?"}`
      : https.reachable === false
        ? "⚠ hostname HTTPS unreachable"
        : "◌ hostname HTTPS not measured";
  const cloudflareMode = retiredWan
    ? "☁ TrueNAS UI via Cloudflare Tunnel + Access :443"
    : "☁ Cloudflare Tunnel is not on the TrueNAS :7000 pfSense/HAProxy path";

  const freshness = probeFreshnessText(data);
  summary.textContent = `${freshness} · ${runtimeMode} · ${httpsMode} · ${apiMode} · ${cloudflareMode} · ${internalText} · ${publicText} · ${catalog}fan-out budget ${budget}s · concurrency ${concurrency} · ${tlsMode}`;
  detailsSummary.textContent = `Homelab probe fan-out · ${rows.length} observed rows · LAN ${internalSampled}/${internalEligible} · public ${publicSampled}/${publicEligible}`;

  list.innerHTML = rows
    .map((row) => {
      const state = row?.timed_out === true ? "warn" : row?.state || "warn";
      const scope = row?.probe_scope || "unknown";
      const latency =
        row?.latency_ms != null
          ? `${row.latency_ms} ms`
          : row?.timed_out === true
            ? "deadline"
            : "—";
      const source = row?.probe_source;
      const age = Number(row?.probe_age_seconds);
      const provenance =
        source === "memory"
          ? `cache${Number.isFinite(age) ? ` ${Math.round(age)}s` : ""}`
          : source === "origin"
            ? "fresh"
            : source === "deadline"
              ? "deadline"
              : "";
      const stateText =
        row?.timed_out === true
          ? `deadline · ${row?.error || "fan-out budget exceeded"}`
          : row?.error_kind
            ? `${row.error_kind} · ${row?.error || state}`
            : row?.error || state;
      const stateWithProvenance = [stateText, provenance]
        .filter(Boolean)
        .join(" · ");
      return (
        `<div class="truenas-probe-row truenas-probe-row--${escapeText(state)}">` +
        `<span class="truenas-probe-name">${escapeText(row?.name || row?.id || "probe")} · ${escapeText(scope)}</span>` +
        `<span class="truenas-probe-target">${escapeText(probeTarget(row, scope))}</span>` +
        `<span class="truenas-probe-state">${escapeText(stateWithProvenance)}</span>` +
        `<span class="truenas-probe-latency">${escapeText(latency)}</span>` +
        "</div>"
      );
    })
    .join("");
}

function diagnosticsUnavailable(data, truenas) {
  const diagnostics = truenas?.diagnostics;
  const httpsUp = truenas?.public?.reachable === true;
  if (data?.timed_out === true || diagnostics?.error_kind === "deadline") {
    return {
      tone: httpsUp ? "warn" : "fail",
      state: httpsUp
        ? "diagnostics timeout · HTTPS up"
        : "homelab diagnostics timeout",
      detail: httpsUp
        ? "Aggregate TrueNAS diagnostics exceeded their deadline, but the bounded HTTPS listener probe succeeded. Appliance liveness remains confirmed; authenticated API status is unconfirmed."
        : diagnostics?.detail ||
          data?.error ||
          "aggregate homelab diagnostic deadline exceeded",
    };
  }
  return {
    tone: httpsUp ? "warn" : "fail",
    state: httpsUp
      ? "diagnostics unavailable · HTTPS up"
      : "diagnostics unavailable",
    detail: httpsUp
      ? "TrueNAS HTTPS is reachable, but detailed diagnostics are missing from /api/homelab/health."
      : "TrueNAS diagnostics are missing from /api/homelab/health.",
  };
}

function render(data) {
  const truenas = data?.truenas;
  const measuredStages = truenas?.diagnostics?.stages;
  const pipeline = document.getElementById("truenas-pipeline");
  const state = document.getElementById("truenas-platform-state");
  const target = document.getElementById("truenas-platform-target");
  const error = document.getElementById("truenas-platform-error");
  if (!pipeline || !state || !target || !error) return;

  lastRenderedSnapshot = data;
  renderProbeFanout(data);
  error.hidden = true;
  error.textContent = "";
  target.textContent = targetText(truenas);
  renderIngressBlock(data, target);
  installCrowdsecDecisions();

  if (!Array.isArray(measuredStages) || measuredStages.length === 0) {
    const unavailable = diagnosticsUnavailable(data, truenas);
    pipeline.innerHTML = "";
    state.className = `truenas-platform-state truenas-platform-state--${unavailable.tone}`;
    state.textContent = unavailable.state;
    error.hidden = false;
    error.textContent = unavailable.detail;
    return;
  }

  const stages = trafficStages(data, measuredStages);
  let html = "";
  stages.forEach((stage, index) => {
    if (index > 0) html += renderConnector(stages[index - 1], stage);
    html += renderStage(stage);
  });
  // Unchanged stages keep their nodes and the labels other modules decorate.
  if (html !== lastPipelineHtml || !pipeline.childElementCount) {
    pipeline.innerHTML = html;
    lastPipelineHtml = html;
  }

  const ingressBlock = data?.pfsense?.dns?.ingress_block;
  const overall = truenas?.state || "fail";
  const applianceState = truenas?.appliance_state || overall;
  const ingressState = truenas?.public_ingress_state || overall;
  const api = truenas?.api || {};
  const rawTls = measuredStages?.find?.((stage) => stage?.id === "tls");
  const runtimeError = data?.truenas_runtime_error;
  if (truenas?.diagnostics?.path_mode === "pfsense_retired") {
    // Blue: not observable from this vantage by design, never a DOWN.
    state.className = "truenas-platform-state truenas-platform-state--expected";
    state.textContent = "not observed off-LAN · WAN :7000 retired";
  } else if (ingressBlock?.state === "blocked") {
    state.className = "truenas-platform-state truenas-platform-state--fail";
    state.textContent = "blocked by Snort/PF";
  } else {
    state.className = `truenas-platform-state truenas-platform-state--${applianceState}`;
    const failureState = apiFailureState(api);
    if (api.stage === "missing_api_key") {
      state.textContent = "authentication blocked · API key missing";
    } else if (api.stage === "invalid_api_key_reference") {
      state.textContent = "authentication failed · invalid secret reference";
    } else if (failureState) {
      state.textContent = failureState;
    } else if (api.reachable === true) {
      const version = api.version ? ` · ${api.version}` : "";
      const cached = api.cached === true ? " · cached" : "";
      const platform =
        applianceState === "ok" ? "" : ` · appliance ${applianceState}`;
      const ingress = ` · WAN ingress ${ingressState}`;
      const transport =
        rawTls?.state === "warn" ? " · raw TLS evidence conflict" : "";
      state.textContent = `TrueNAS API healthy${version}${cached}${platform}${ingress}${transport}`;
    } else {
      state.textContent = `appliance ${applianceState} · WAN ingress ${ingressState}`;
    }
  }

  const notes = [];
  if (data?._stale_ui_snapshot === true) {
    notes.push(
      "Last rendered TrueNAS/probe snapshot retained while aggregate health refresh is unavailable.",
    );
  }
  if (data?._aggregate_enrichment_error) {
    notes.push(
      `Aggregate enrichment unavailable: ${data._aggregate_enrichment_error}`,
    );
  }
  if (runtimeError) {
    notes.push(`TrueNAS runtime: ${String(runtimeError)}`);
  } else if (api.stage === "source_allowlist") {
    notes.push(
      `TrueNAS connection: ${String(api.error || "source IP is not allowlisted")} · verify System → Advanced Settings → Allowed IP Addresses for the observer source IP.`,
    );
  } else if (api.stage === "access_denied") {
    notes.push(
      `TrueNAS API authorization: ${String(api.error || "authenticated identity lacks permission")} · connection/authentication succeeded far enough to distinguish this from the HTTPS listener and source allowlist.`,
    );
  }
  if (notes.length > 0) {
    error.hidden = false;
    error.textContent = notes.join(" · ");
  }
}

function renderFetchFailure(errorValue) {
  const message = String(errorValue?.message || errorValue);
  if (lastRenderedSnapshot) {
    render({
      ...lastRenderedSnapshot,
      _aggregate_enrichment_error: `Health snapshot refresh unavailable: ${message}`,
      _stale_ui_snapshot: true,
    });
    return;
  }

  const state = document.getElementById("truenas-platform-state");
  const error = document.getElementById("truenas-platform-error");
  const pipeline = document.getElementById("truenas-pipeline");
  if (state) {
    state.className = "truenas-platform-state truenas-platform-state--warn";
    state.textContent = "health snapshot unavailable";
  }
  if (pipeline && !pipeline.children.length) pipeline.innerHTML = "";
  if (error) {
    error.hidden = false;
    error.textContent = `Aggregate health snapshot unavailable: ${message}. Raw probe authentication does not mark TrueNAS or the probe fan-out down.`;
  }
}

export async function loadTrueNas() {
  try {
    const aggregate = await fetchHomelabHealth();
    render(aggregate);
  } catch (aggregateError) {
    renderFetchFailure(aggregateError);
  }
}
