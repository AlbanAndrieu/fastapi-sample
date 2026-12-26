import { createDisclosureState } from "./api-disclosure-state.js";
import { escapeText } from "./api-health-ui.js";
import { fetchHomelabProbeMatrix } from "./api-homelab-health.js";
import {
  deadlineDetailText,
  phaseDetailText,
  phaseSummaryText,
  sanitizedDeadlinePhaseCounts,
  sanitizedPhaseTiming,
} from "./api-probe-phase-timing.js";

const UPDATE_EVENT = "homelab-probes:update";
const LOADING_EVENT = "homelab-probes:loading";
const ERROR_EVENT = "homelab-probes:error";
const DASHBOARD_ID = "truenas-probe-dashboard";

let lastPayload = null;
let lastConnectionMatrix = null;
let lastRelay = null;
let lastConnectionMeta = { state: "unknown", ageSeconds: null };
let browserWarmupObservedAt = null;
let browserWarmupCompletedInSeconds = null;
let refreshInFlight = false;
let previousStateByKey = new Map();
let lastChangeByKey = new Map();
const operatorFilter = { query: "", scope: "all", state: "all" };

function finiteNumber(value, fallback = 0) {
  const number = Number(value);
  return Number.isFinite(number) ? number : fallback;
}

function clampPercent(value) {
  return Math.max(0, Math.min(100, finiteNumber(value)));
}

function humanSeconds(value) {
  const seconds = Math.max(0, Math.round(finiteNumber(value)));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  const remainder = seconds % 60;
  return remainder ? `${minutes}m ${remainder}s` : `${minutes}m`;
}

function probeRows(data) {
  const internal = Array.isArray(data?.internal_services)
    ? data.internal_services.map((row) => ({ ...row, probe_scope: "LAN" }))
    : [];
  const publicRows = Array.isArray(data?.public_probe_results)
    ? data.public_probe_results.map((row) => ({
        ...row,
        probe_scope: "public",
      }))
    : [];
  const current = [...internal, ...publicRows];
  const present = new Set(current.map((row) => `${row.probe_scope}:${row.id}`));
  const unobserved = (scope, scopeSummary) => {
    const slots = Array.isArray(scopeSummary?.unobserved_slots)
      ? scopeSummary.unobserved_slots
      : [];
    return slots
      .filter((item) => item?.id && !present.has(`${scope}:${item.id}`))
      .map((item) => ({
        id: item.id,
        name: item.name,
        probe_interval_seconds: item.probe_interval_seconds,
        // Never synthesize private LAN targets from public catalog metadata.
        ...(scope === "public" && item.url ? { url: item.url } : {}),
        probe_scope: scope,
        probe_source: "unobserved",
        state: "unknown",
        reachable: null,
      }));
  };
  return [
    ...current,
    ...unobserved("public", data?.probe_summary?.public),
    ...(data?.internal_probes_enabled === true
      ? unobserved("LAN", data?.probe_summary?.internal)
      : []),
  ];
}

// Verdicts signés relayés par TrueNAS (Cloud) : provenance « via Relay », hors couverture.
// Détails signés optionnels (énumérations et entiers bornés côté serveur).
// Ils expliquent l'état relayé, sans jamais le modifier.
function relayDetail(item) {
  const parts = [];
  if (item.direct) parts.push(`direct ${item.direct}`);
  if (item.lan) parts.push(`LAN ${item.lan}`);
  if (item.runtime) parts.push(`container ${item.runtime}`);
  if (typeof item.tls === "boolean")
    parts.push(item.tls ? "TLS trusted" : "TLS untrusted");
  if (item.exposure) parts.push(`${item.exposure} exposure`);
  if (item.schedule === "night") parts.push("night window");
  return parts.join(" · ");
}

export function relayRows(relay) {
  const services = Array.isArray(relay?.services) ? relay.services : [];
  return services
    .filter((item) => typeof item?.id === "string")
    .map((item) => {
      const age = finiteNumber(item.age_seconds, Number.NaN);
      const state = ["ok", "warn", "fail", "scheduled"].includes(item.state)
        ? item.state
        : "unknown";
      return {
        id: item.id,
        name: item.id,
        probe_scope: "Relay",
        probe_source: "relay",
        state,
        // Âge absent ou preuve périmée : affichée stale, jamais verte.
        probe_stale: item.stale !== false || !Number.isFinite(age),
        probe_age_seconds: Number.isFinite(age) ? age : null,
        ...(Number.isInteger(item.http) ? { http_status: item.http } : {}),
        ...(Number.isInteger(item.ms) ? { latency_ms: item.ms } : {}),
        ...(relayDetail(item) ? { relay_detail: relayDetail(item) } : {}),
        ...(item.lifecycle ? { lifecycle: item.lifecycle } : {}),
        // Même règle que le lot 1 : planned/disabled hors « ok » = attendu.
        ...(item.state === "inactive" || (item.lifecycle && state !== "ok")
          ? { not_deployed: true }
          : {}),
      };
    });
}

function relayNote(relay) {
  if (!relay) return "";
  if (relay.enabled !== true) return "Relay consumer disabled on this runtime";
  const rows = relayRows(relay);
  if (!rows.length) return "No valid relayed batch for this catalogue revision";
  const stale = rows.filter((row) => row.probe_stale).length;
  const batch = finiteNumber(relay.batch_age_seconds, Number.NaN);
  return `${rows.length} services via Relay · ${stale} stale${Number.isFinite(batch) ? ` · batch ≈${humanSeconds(batch)} old` : ""}`;
}

function scopeMetrics(summary, enabled = true) {
  const evidence = summary?.evidence || {};
  const eligible = enabled ? finiteNumber(summary?.eligible) : 0;
  const sampled = enabled
    ? finiteNumber(summary?.sampled ?? summary?.scheduled)
    : 0;
  const known = enabled ? finiteNumber(evidence?.known) : 0;
  const fresh = enabled ? finiteNumber(evidence?.fresh) : 0;
  const cached = enabled ? finiteNumber(evidence?.cached) : 0;
  return {
    enabled,
    eligible,
    sampled,
    known,
    fresh,
    cached,
    coverage: eligible > 0 ? clampPercent((known / eligible) * 100) : 100,
    timedOut: enabled ? finiteNumber(summary?.timed_out) : 0,
    phaseTiming: enabled ? sanitizedPhaseTiming(summary?.timing) : null,
    deadlinePhases: enabled
      ? sanitizedDeadlinePhaseCounts(summary?.deadline_phase_counts)
      : null,
    cacheTtl: finiteNumber(summary?.evidence?.evidence_ttl_seconds),
  };
}

function classifyKnownRows(rows) {
  const counts = {
    ok: 0,
    warn: 0,
    fail: 0,
    expected: 0,
    stale: 0,
    deadline: 0,
  };
  for (const row of rows) {
    if (row?.probe_source === "deadline") {
      counts.deadline += 1;
      continue;
    }
    if (row?.probe_source !== "origin" && row?.probe_source !== "memory") {
      continue;
    }
    if (row?.probe_stale === true) {
      counts.stale += 1;
      continue;
    }
    // Catalogue planned/disabled : échec attendu, jamais compté comme panne.
    if (row?.not_deployed === true) {
      counts.expected += 1;
      continue;
    }
    const state = row?.state;
    if (state === "ok" || state === "warn" || state === "fail") {
      counts[state] += 1;
    } else {
      counts.warn += 1;
    }
  }
  return counts;
}

// Every missing slot belongs to exactly one category. A stale or timed-out
// slot also belongs to the coverage gap, not an additional segment.
function coverageGap(rows, unknown) {
  const missing = rows.filter((row) => {
    const state = stateLabel(row);
    return ["stale", "deadline", "not_executed"].includes(state);
  });
  const stale = Math.min(
    unknown,
    missing.filter((row) => stateLabel(row) === "stale").length,
  );
  const deadline = Math.min(
    unknown - stale,
    missing.filter((row) => stateLabel(row) === "deadline").length,
  );
  const unobserved = Math.max(0, unknown - stale - deadline);
  return { stale, deadline, unobserved, rows: missing };
}

function progressModel(data) {
  const summary = data?.probe_summary || {};
  const internalEnabled =
    data?.internal_probes_enabled ?? summary?.internal?.enabled ?? false;
  const publicScope = scopeMetrics(summary.public || {}, true);
  const internalScope = scopeMetrics(summary.internal || {}, internalEnabled);
  const rows = probeRows(data);
  const counts = classifyKnownRows(rows);
  const catalogCount = finiteNumber(summary?.catalog_service_count);
  const catalogObservable = finiteNumber(
    summary?.catalog_observable_service_count,
  );
  const catalogUnconfigured = finiteNumber(
    summary?.catalog_unconfigured_service_count,
  );
  const disabledLanSlots = finiteNumber(
    summary?.internal_disabled_eligible_slots,
  );
  const unsampledPublic = finiteNumber(
    summary?.unsampled_current_window?.public,
  );
  const unsampledInternal = finiteNumber(
    summary?.unsampled_current_window?.internal,
  );
  const eligible = publicScope.eligible + internalScope.eligible;
  const known = publicScope.known + internalScope.known;
  const unknown = Math.max(0, eligible - known);
  const coverage = eligible > 0 ? clampPercent((known / eligible) * 100) : 100;
  const healthy = counts.ok;
  const healthyCoverage =
    eligible > 0 ? clampPercent((healthy / eligible) * 100) : 100;
  return {
    publicScope,
    internalScope,
    rows,
    counts,
    eligible,
    known,
    unknown,
    gap: coverageGap(rows, unknown),
    coverage,
    healthy,
    healthyCoverage,
    catalogCount,
    catalogObservable,
    catalogUnconfigured,
    disabledLanSlots,
    unsampledPublic,
    unsampledInternal,
  };
}

function estimatedWarmupSeconds(data, model) {
  const runtimeEstimate = finiteNumber(
    data?.probe_runtime?.estimated_full_cycle_seconds,
    Number.NaN,
  );
  if (Number.isFinite(runtimeEstimate) && runtimeEstimate > 0) {
    return runtimeEstimate;
  }
  const cadences = model.rows
    .map((row) => finiteNumber(row?.probe_interval_seconds, Number.NaN))
    .filter((value) => Number.isFinite(value) && value > 0);
  return cadences.length ? Math.max(...cadences) : null;
}

function progressSegment(count, eligible, kind, label) {
  if (eligible <= 0 || count <= 0) return "";
  const width = clampPercent((count / eligible) * 100);
  return `<span class="probe-coverage-segment probe-coverage-segment--${kind}" style="width:${width}%" title="${escapeText(label)}"></span>`;
}

function progressBar(model) {
  const { counts, eligible, gap } = model;
  return (
    '<div class="probe-coverage-track" role="img" aria-label="Probe evidence and health coverage">' +
    progressSegment(counts.ok, eligible, "ok", `${counts.ok} healthy`) +
    progressSegment(counts.warn, eligible, "warn", `${counts.warn} warning`) +
    progressSegment(counts.fail, eligible, "fail", `${counts.fail} failed`) +
    progressSegment(
      counts.expected,
      eligible,
      "expected",
      `${counts.expected} expected (catalogue planned/disabled)`,
    ) +
    progressSegment(gap.stale, eligible, "stale", `${gap.stale} stale`) +
    progressSegment(
      gap.deadline,
      eligible,
      "deadline",
      `${gap.deadline} deadline without evidence`,
    ) +
    progressSegment(
      gap.unobserved,
      eligible,
      "unknown",
      `${gap.unobserved} not yet observed`,
    ) +
    "</div>"
  );
}

function scopeCard(label, icon, scope, note = "") {
  const extra = note ? `<small>${escapeText(note)}</small>` : "";
  if (!scope.enabled) {
    return `<div class="probe-scope-card"><span>${icon} ${escapeText(label)}</span><strong>disabled</strong><small>Excluded from coverage denominator</small>${extra}</div>`;
  }
  const phaseText = phaseSummaryText(
    scope.phaseTiming,
    scope.sampled,
    scope.timedOut,
    scope.deadlinePhases,
  );
  return (
    '<div class="probe-scope-card">' +
    `<span>${icon} ${escapeText(label)}</span>` +
    `<strong>${scope.coverage.toFixed(1)}%</strong>` +
    `<small>${scope.known}/${scope.eligible} observed · ${scope.fresh} latest · ${scope.cached} retained</small>` +
    (phaseText ? `<small>${escapeText(phaseText)}</small>` : "") +
    extra +
    "</div>"
  );
}

function runtimeWarmupDetail(data) {
  const runtime = data?.probe_runtime || {};
  const uptime = finiteNumber(runtime?.uptime_seconds, Number.NaN);
  if (Number.isFinite(uptime)) {
    const startedAt = String(runtime?.started_at || "").trim();
    return `probe worker uptime ${humanSeconds(uptime)}${startedAt ? ` · started ${startedAt}` : ""}`;
  }

  if (browserWarmupObservedAt == null) browserWarmupObservedAt = Date.now();
  return `backend uptime unavailable · dashboard open for ${humanSeconds((Date.now() - browserWarmupObservedAt) / 1000)} (not worker age)`;
}

function warmupPhase(model) {
  if (model.coverage >= 100) return "phase 4/4 · rolling evidence ready";
  if (model.publicScope.coverage >= 100 && model.internalScope.enabled) {
    return "phase 3/4 · public ready, LAN converging";
  }
  if (model.known > 0) return "phase 2/4 · rotating evidence accumulating";
  return "phase 1/4 · awaiting first bounded wave";
}

function warmupText(data, model) {
  if (model.coverage < 100 && browserWarmupObservedAt == null) {
    browserWarmupObservedAt = Date.now();
  }
  if (
    model.coverage >= 100 &&
    browserWarmupObservedAt != null &&
    browserWarmupCompletedInSeconds == null
  ) {
    browserWarmupCompletedInSeconds = Math.max(
      0,
      Math.round((Date.now() - browserWarmupObservedAt) / 1000),
    );
  }

  const estimate = estimatedWarmupSeconds(data, model);
  const estimateSource = data?.probe_runtime?.estimate_source;
  const estimateText = estimate
    ? estimateSource === "eligible_catalog"
      ? ` · minimum full rotation ≈${humanSeconds(estimate)} (only if each API window refreshes)`
      : ` · longest observed cadence ≈${humanSeconds(estimate)} (not a full-cycle estimate)`
    : "";
  const runtimeDetail = runtimeWarmupDetail(data);
  if (model.coverage >= 100) {
    return `✅ Full rolling evidence coverage · ${warmupPhase(model)} · ${runtimeDetail}${estimateText}`;
  }
  return `🧊 Evidence warm-up · ${warmupPhase(model)} · ${model.known}/${model.eligible} probe slots observed · ${runtimeDetail}${estimateText}`;
}

function cacheText(data) {
  const cache = data?.probe_cache || {};
  const age = finiteNumber(cache.age_seconds);
  const ttl = finiteNumber(cache.ttl_seconds, 30);
  const next = Math.max(0, ttl - age);
  if (cache.source === "origin") {
    return `Latest rotating wave completed · next window due in ≈${humanSeconds(next)}`;
  }
  if (cache.source === "memory") {
    return `Cached snapshot ${humanSeconds(age)} old · next rotating window due in ≈${humanSeconds(next)}`;
  }
  return "Probe cache state unknown";
}

function stateLabel(row) {
  if (row?.probe_source === "unobserved") return "not_executed";
  if (row?.probe_source === "deadline" || row?.timed_out === true) {
    return "deadline";
  }
  if (row?.probe_stale === true) return "stale";
  // Échec attendu : le catalogue V2 déclare la ressource planned/disabled.
  if (row?.not_deployed === true) return "expected";
  return row?.state || "unknown";
}

function stateClass(row) {
  const state = stateLabel(row);
  if (state === "ok") return "ok";
  if (state === "fail") return "fail";
  if (state === "expected") return "expected";
  if (state === "warn" || state === "deadline" || state === "stale") {
    return "warn";
  }
  return "unknown";
}

function rowKey(row) {
  return `${row?.id || row?.name || "probe"}:${row?.probe_scope || "scope"}`;
}

function captureStateChanges(rows) {
  const changes = new Map();
  const nextStates = new Map();
  for (const row of rows) {
    const key = rowKey(row);
    const after = stateLabel(row);
    const before = previousStateByKey.get(key);
    nextStates.set(key, after);
    if (before && before !== after) changes.set(key, `${before} → ${after}`);
  }
  previousStateByKey = nextStates;
  lastChangeByKey = changes;
}

function errorCategory(row) {
  const canonical = String(row?.diagnostic_category || "");
  if (/^[A-Z_]{2,32}$/.test(canonical)) return canonical;
  const state = stateLabel(row);
  const kind = String(
    row?.error_kind || row?.probe_refresh_error || row?.error || "",
  ).toLowerCase();
  if (state === "deadline" || row?.timed_out === true) return "DEADLINE";
  if (row?.probe_source === "unobserved") return "NO_EVIDENCE";
  if (row?.probe_stale === true) return "STALE";
  // Un verdict relayé n'a pas de cause d'échec transmise : n'en inventer aucune.
  if (row?.probe_source === "relay") return "";
  if (row?.cloudflare_service_token_rejected === true) return "AUTH_FAILED";
  // F14: a 5xx past Access must not hide behind the copied anonymous Access signal.
  if (row?.origin_reached === true && row?.http_status >= 500)
    return "ORIGIN_ERROR";
  if (
    row?.public_probe_verification === "access_protected_origin_unverified" ||
    row?.public_probe_auth_mode === "cloudflare_access_blocked" ||
    row?.cloudflare_access_signal === true ||
    row?.cloudflare_default_deny === true
  )
    return "ACCESS_PROTECTED";
  if (
    row?.public_probe_verification === "origin_unverified" ||
    row?.public_probe_verification === "authenticated_origin_unverified"
  )
    return "ORIGIN_UNVERIFIED";
  if (kind.includes("timeout") || kind.includes("timed out")) return "TIMEOUT";
  if (kind.includes("dns") || kind.includes("getaddrinfo")) return "DNS";
  if (
    kind.includes("tls") ||
    kind.includes("ssl") ||
    kind.includes("certificate")
  )
    return "TLS";
  if (
    kind.includes("connect") ||
    kind.includes("socket") ||
    kind.includes("refused")
  )
    return "TCP";
  if (row?.application_error || kind.includes("application"))
    return "APPLICATION";
  if (
    kind.includes("config") ||
    kind.includes("missing") ||
    kind.includes("not_configured")
  )
    return "CONFIG";
  if (state !== "ok" && (row?.http_status || kind.includes("http")))
    return "HTTP";
  if (row?.probe_refresh_error) return "REFRESH";
  if (state === "warn") return "UNCLASSIFIED_WARNING";
  if (state === "fail") return "UNKNOWN_FAILURE";
  return "";
}

function stateChangeLabel(row) {
  return lastChangeByKey.get(rowKey(row)) || "";
}

function matchesOperatorFilter(row) {
  const query = operatorFilter.query.trim().toLowerCase();
  const scope = String(row?.probe_scope || "");
  const state = stateLabel(row);
  if (operatorFilter.scope !== "all" && scope !== operatorFilter.scope)
    return false;
  if (
    operatorFilter.state === "problems" &&
    (state === "ok" || state === "expected")
  )
    return false;
  if (operatorFilter.state === "unknown" && state === "not_executed")
    return true;
  if (
    !["all", "problems"].includes(operatorFilter.state) &&
    state !== operatorFilter.state
  )
    return false;
  if (!query) return true;
  return [
    row?.name,
    row?.id,
    row?.url,
    row?.host,
    row?.error_kind,
    errorCategory(row),
  ]
    .filter(Boolean)
    .some((value) => String(value).toLowerCase().includes(query));
}

function sanitizedDiagnostics(data, model) {
  return {
    checked_at: data?.checked_at || null,
    refresh_elapsed_ms: finiteNumber(data?.refresh_elapsed_ms),
    evidence_coverage: Number(model.coverage.toFixed(1)),
    healthy_coverage: Number(model.healthyCoverage.toFixed(1)),
    eligible_slots: model.eligible,
    known_slots: model.known,
    missing_slots: model.gap.rows.map((row) => ({
      id: row.id,
      scope: row.probe_scope,
      reason: stateLabel(row),
      age_seconds: row.probe_age_seconds ?? null,
      interval_seconds: row.probe_interval_seconds ?? null,
    })),
    public: model.publicScope,
    lan: model.internalScope,
    probe_runtime: data?.probe_runtime || null,
    issues: model.rows
      .filter((row) => stateLabel(row) !== "ok")
      .map((row) => ({
        id: row?.id || null,
        name: row?.name || null,
        scope: row?.probe_scope || null,
        state: stateLabel(row),
        source: row?.probe_source || null,
        error_category: errorCategory(row) || null,
        error_kind: row?.error_kind || null,
        age_seconds: row?.probe_age_seconds ?? null,
        interval_seconds: row?.probe_interval_seconds ?? null,
      })),
  };
}

function targetHtml(row) {
  if (row?.probe_source === "relay") {
    return "<code>signed TrueNAS verdict · no target probed from here</code>";
  }
  if (row?.probe_scope === "LAN") {
    const target =
      row?.host && row?.port != null
        ? `${row.host}:${row.port}`
        : row?.probe_source === "unobserved"
          ? "LAN endpoint not disclosed · awaiting probe"
          : "LAN target missing";
    return `<code>${escapeText(target)}</code>`;
  }
  const target = String(
    row?.url ||
      (row?.probe_source === "unobserved"
        ? "public URL not declared"
        : "public target missing"),
  );
  if (/^https?:\/\//i.test(target)) {
    return `<a href="${escapeText(target)}" target="_blank" rel="noopener noreferrer">${escapeText(target)}</a>`;
  }
  return `<code>${escapeText(target)}</code>`;
}

function observationText(row) {
  if (row?.probe_source === "unobserved") {
    const cadence = finiteNumber(row?.probe_interval_seconds, Number.NaN);
    return `Not executed / no retained evidence in this worker${Number.isFinite(cadence) ? ` · rotation interval ≈${humanSeconds(cadence)}` : ""}`;
  }
  const age = finiteNumber(row?.probe_age_seconds, Number.NaN);
  const interval = finiteNumber(row?.probe_interval_seconds, Number.NaN);
  const next = finiteNumber(row?.next_probe_in_seconds, Number.NaN);
  const parts = [];
  const observedAt = String(row?.probe_observed_at || "").trim();
  if (/^\d{4}-\d{2}-\d{2}T/.test(observedAt)) {
    parts.push(`observed ${observedAt.slice(0, 25)}`);
  }
  if (Number.isFinite(age)) parts.push(`${humanSeconds(age)} ago`);
  if (Number.isFinite(interval)) {
    parts.push(`cadence ≈${humanSeconds(interval)}`);
  }
  if (Number.isFinite(next))
    parts.push(`next eligible ≈${humanSeconds(next)} (requires refresh)`);
  if (Number.isFinite(age) && Number.isFinite(interval) && interval > 0) {
    parts.push(`freshness ${(age / interval).toFixed(1)}x cadence`);
  }
  return parts.length ? parts.join(" · ") : "observation timing unavailable";
}

function rowDetail(row) {
  const parts = [];
  if (row?.http_status) parts.push(`HTTP ${row.http_status}`);
  if (row?.latency_ms != null) parts.push(`${row.latency_ms} ms`);
  if (row?.error_kind) parts.push(row.error_kind);
  if (row?.relay_detail) parts.push(row.relay_detail);
  if (row?.public_probe_verification) {
    parts.push(`origin verification: ${row.public_probe_verification}`);
  }
  if (row?.probe_refresh_error) {
    parts.push(`refresh: ${row.probe_refresh_error}`);
  } else if (row?.error) {
    parts.push(row.error);
  }
  const phases = phaseDetailText(row?.probe_timing);
  if (phases) parts.push(phases);
  const deadline = deadlineDetailText(row);
  if (deadline) parts.push(deadline);
  return parts.join(" · ") || "no error detail";
}

function probeRow(row) {
  const kind = stateClass(row);
  const source = row?.probe_source || "unknown";
  const category = errorCategory(row);
  const changed = stateChangeLabel(row);
  const sourceLabel =
    source === "origin"
      ? "latest"
      : source === "memory"
        ? "retained"
        : source === "relay"
          ? "via Relay"
          : source;
  return (
    `<div class="probe-dashboard-row probe-dashboard-row--${kind}">` +
    '<div class="probe-dashboard-row-main">' +
    `<strong>${escapeText(row?.name || row?.id || "probe")}</strong>` +
    `<span class="probe-scope-badge">${escapeText(row?.probe_scope || "scope")}</span>` +
    `<span class="probe-state-badge probe-state-badge--${kind}">${escapeText(stateLabel(row))}</span>` +
    `<span class="probe-source-badge">${escapeText(sourceLabel)}</span>` +
    (category
      ? `<span class="probe-error-badge">${escapeText(category)}</span>`
      : "") +
    (changed
      ? `<span class="probe-change-badge">${escapeText(changed)}</span>`
      : "") +
    "</div>" +
    `<div class="probe-dashboard-target">${targetHtml(row)}</div>` +
    `<div class="probe-dashboard-timing">${escapeText(observationText(row))}</div>` +
    `<div class="probe-dashboard-detail">${escapeText(rowDetail(row))}</div>` +
    "</div>"
  );
}

function severity(row) {
  const state = stateLabel(row);
  if (state === "fail") return 0;
  if (state === "deadline") return 1;
  if (state === "warn" || state === "stale") return 2;
  return 3;
}

function sortedRows(rows, previous = false) {
  return [...rows].sort((left, right) => {
    if (previous) {
      return (
        finiteNumber(left?.probe_age_seconds) -
        finiteNumber(right?.probe_age_seconds)
      );
    }
    const stateOrder = severity(left) - severity(right);
    if (stateOrder !== 0) return stateOrder;
    return finiteNumber(right?.latency_ms) - finiteNumber(left?.latency_ms);
  });
}

const fanoutDisclosures = createDisclosureState();

function replaceDisclosure(host, html) {
  fanoutDisclosures.remember(host.id, host.querySelector("details"));
  host.innerHTML = html;
  const detail = host.querySelector("details");
  if (detail) detail.open = fanoutDisclosures.resolve(host.id, detail.open);
}

function groupHtml(
  title,
  description,
  rows,
  previous = false,
  collapsed = false,
) {
  const open = collapsed ? "" : " open";
  const body =
    rows.length === 0
      ? '<div class="probe-dashboard-empty">No rows in this group.</div>'
      : `<div class="probe-dashboard-rows">${sortedRows(rows, previous).map(probeRow).join("")}</div>`;
  return (
    `<details class="probe-dashboard-group"${open}>` +
    `<summary>${escapeText(title)} · ${rows.length}</summary>` +
    `<p>${escapeText(description)}</p>` +
    body +
    "</details>"
  );
}

function connectionMatrixHtml(report, meta = lastConnectionMeta) {
  const rows = Array.isArray(report?.rows) ? report.rows : [];
  if (!rows.length) return "";
  const generated = Date.parse(String(report?.generated_at || ""));
  const measuredAge = Number.isFinite(generated)
    ? (Date.now() - generated) / 1000
    : Number.NaN;
  const sourceAge = finiteNumber(meta?.ageSeconds, Number.NaN);
  const age = Math.max(
    Number.isFinite(measuredAge) ? measuredAge : 0,
    Number.isFinite(sourceAge) ? sourceAge : 0,
  );
  // Do not keep a green badge after the health-board snapshot expires.
  const stale = meta?.state === "stale" || age > 180;
  const content = rows
    .map((row) => {
      const state = stale
        ? "unknown"
        : ["ok", "warn", "fail"].includes(row?.state)
          ? row.state
          : "unknown";
      const observed = String(row?.observed_at || "").trim();
      const provenance = [row?.source || "unverified", observed]
        .filter(Boolean)
        .join(" · ");
      return (
        `<div class="probe-dashboard-row probe-dashboard-row--${state}">` +
        '<div class="probe-dashboard-row-main">' +
        `<strong>${escapeText(row?.label || row?.id || "Connection")}</strong>` +
        `<span class="probe-state-badge probe-state-badge--${state}">${escapeText(state)}</span>` +
        (row?.http_status
          ? `<span class="probe-source-badge">HTTP ${escapeText(row.http_status)}</span>`
          : "") +
        (row?.diagnostic_category
          ? `<span class="probe-error-badge">${escapeText(row.diagnostic_category)}</span>`
          : "") +
        "</div>" +
        `<div class="probe-dashboard-detail">${escapeText(row?.detail || "No evidence")}</div>` +
        `<div class="probe-dashboard-timing">${escapeText(provenance)}</div>` +
        "</div>"
      );
    })
    .join("");
  const counts = report?.counts || {};
  const total = rows.length;
  const freshness = stale
    ? `STALE snapshot ≈${humanSeconds(age)} old · historical state only`
    : `health-board ${meta?.state || "unknown"} · evidence age ≈${humanSeconds(age)}`;
  return (
    '<details class="probe-dashboard-group" open>' +
    `<summary>Infrastructure connections · ${total} · ${stale ? "historical / unverified" : `${finiteNumber(counts.ok)} observed OK · ${finiteNumber(counts.fail)} failed`}</summary>` +
    `<p>${escapeText(freshness)} · Independent layers: Prometheus scrapes, TrueNAS API/TCP/HTTPS, Cloudflare Tunnel/Access/DNS and FastAPI Cloud. DNS or scrape UP does not establish origin readiness.</p>` +
    `<div class="probe-dashboard-rows">${content}</div>` +
    "</details>"
  );
}

function ensureDashboard() {
  const legacySummary = document.getElementById("truenas-probe-summary");
  const legacyDetails = document.getElementById("truenas-probe-details");
  if (!legacySummary || !legacyDetails) return null;
  legacySummary.hidden = true;
  legacyDetails.hidden = true;

  let root = document.getElementById(DASHBOARD_ID);
  if (root) return root;
  root = document.createElement("details");
  root.id = DASHBOARD_ID;
  root.className = "probe-dashboard";
  root.innerHTML = `
    <summary class="probe-dashboard-heading">
      <div>
        <h4>Homelab probe fan-out</h4>
        <p id="probe-dashboard-activity">Waiting for the first bounded probe snapshot…</p>
      </div>
      <span class="probe-dashboard-collapsed-hint">Details</span>
    </summary>
    <div class="probe-dashboard-body">
      <div class="probe-dashboard-actions">
        <button type="button" id="probe-dashboard-refresh" class="probe-dashboard-refresh">Refresh details</button>
      </div>
      <div class="probe-dashboard-controls" aria-label="Probe operator filters">
        <input id="probe-dashboard-filter" type="search" placeholder="Filter service, target or error…" aria-label="Filter probes" />
        <select id="probe-dashboard-scope" aria-label="Probe scope">
          <option value="all">All scopes</option>
          <option value="public">Public</option>
          <option value="LAN">LAN</option>
          <option value="Relay">via Relay</option>
        </select>
        <select id="probe-dashboard-state" aria-label="Probe state">
          <option value="all">All states</option>
          <option value="problems">Problems only</option>
          <option value="fail">Failed</option>
          <option value="expected">Expected · not active in catalogue</option>
          <option value="warn">Warning</option>
          <option value="deadline">Deadline</option>
          <option value="stale">Stale</option>
          <option value="unknown">Not observed / unknown</option>
          <option value="ok">Healthy</option>
        </select>
        <button type="button" id="probe-dashboard-copy" class="probe-dashboard-refresh">Copy diagnostics</button>
      </div>
    <div class="probe-dashboard-progress" aria-live="polite">
      <div class="probe-dashboard-progress-copy">
        <strong id="probe-dashboard-coverage">0% evidence coverage</strong>
        <span id="probe-dashboard-health">0% healthy coverage</span>
        <span id="probe-dashboard-catalog">Catalogue coverage is not yet available</span>
      </div>
      <div id="probe-dashboard-progress-bar"></div>
      <p id="probe-dashboard-warmup">Probe evidence has not loaded yet.</p>
    </div>
    <div class="probe-dashboard-scopes" id="probe-dashboard-scopes"></div>
    <div id="probe-dashboard-connections"></div>
    <div class="probe-dashboard-legend">
      <span class="probe-legend--ok">● healthy</span><span class="probe-legend--warn">▲ warning</span><span class="probe-legend--fail">■ failed</span><span class="probe-legend--expected" title="Catalogue V2 planned or disabled: a failed probe is expected, not an outage">◆ expected · not active</span><span class="probe-legend--stale">◌ stale</span><span class="probe-legend--deadline">◈ deadline</span><span class="probe-legend--unknown">· not observed</span>
    </div>
    <div id="probe-dashboard-relay"></div>
    <div id="probe-dashboard-latest"></div>
    <div id="probe-dashboard-previous"></div>
    <div id="probe-dashboard-unobserved"></div>
    <p class="probe-dashboard-note">Coverage counts eligible probe slots, not catalog services. Disabled LAN targets are excluded. Probes run only when API snapshots refresh (maximum 12 per scope per 30-second window). Evidence is process-local, not shared between workers; rotating waves and missing evidence can overlap. Rotation estimates are not deadlines, and tab-open time is not backend uptime. Access-protected does not prove that an origin is healthy.</p>
    </div>
  `;
  legacySummary.insertAdjacentElement("beforebegin", root);

  root.addEventListener("toggle", () => {
    if (root.open && lastPayload) renderDashboard(lastPayload);
  });

  const button = root.querySelector("#probe-dashboard-refresh");
  button?.addEventListener("click", async () => {
    if (refreshInFlight) return;
    refreshInFlight = true;
    button.disabled = true;
    button.textContent = "Refreshing…";
    try {
      await fetchHomelabProbeMatrix({ reason: "manual" });
    } catch (error) {
      if (error?.code === "diagnostics_auth_required") {
        const diagnosticsKey = window.prompt(
          "Diagnostics access key required for probe details:",
        );
        if (!diagnosticsKey) {
          renderActivity(
            "🔒 Probe matrix protected; aggregate health remains available.",
          );
        } else {
          try {
            await fetchHomelabProbeMatrix({
              reason: "manual",
              diagnosticsKey: diagnosticsKey.trim(),
            });
          } catch (retryError) {
            renderActivity(
              `⚠ Probe details unavailable: ${String(retryError?.message || retryError)}`,
              true,
            );
          }
        }
      } else if (error?.code === "probe_matrix_unavailable") {
        renderActivity(
          "◌ Raw probe matrix is unavailable on this deployment; the aggregate probe snapshot remains visible.",
        );
      } else {
        renderActivity(
          `⚠ Refresh failed: ${String(error?.message || error)}`,
          true,
        );
      }
    } finally {
      refreshInFlight = false;
      button.disabled = false;
      button.textContent = "Refresh details";
    }
  });
  const filterInput = root.querySelector("#probe-dashboard-filter");
  const scopeSelect = root.querySelector("#probe-dashboard-scope");
  const stateSelect = root.querySelector("#probe-dashboard-state");
  const copyButton = root.querySelector("#probe-dashboard-copy");
  filterInput?.addEventListener("input", () => {
    operatorFilter.query = filterInput.value;
    if (lastPayload) renderDashboard(lastPayload);
  });
  scopeSelect?.addEventListener("change", () => {
    operatorFilter.scope = scopeSelect.value;
    if (lastPayload) renderDashboard(lastPayload);
  });
  stateSelect?.addEventListener("change", () => {
    operatorFilter.state = stateSelect.value;
    if (lastPayload) renderDashboard(lastPayload);
  });
  copyButton?.addEventListener("click", async () => {
    if (!lastPayload || !navigator.clipboard?.writeText) {
      renderActivity(
        "⚠ Clipboard diagnostics are unavailable in this browser context.",
        true,
      );
      return;
    }
    const model = progressModel(lastPayload);
    await navigator.clipboard.writeText(
      JSON.stringify(sanitizedDiagnostics(lastPayload, model), null, 2),
    );
    renderActivity(
      "✓ Sanitized probe diagnostics copied without URLs or credential material.",
    );
  });
  return root;
}

function renderActivity(message, warning = false) {
  const activity = document.getElementById("probe-dashboard-activity");
  if (!activity) return;
  activity.textContent = message;
  activity.classList.toggle("probe-dashboard-warning", warning);
}

function clarifyRuntimeTimeout(data) {
  const error = document.getElementById("truenas-platform-error");
  if (!error || data?.truenas?.api?.reachable !== true) return;
  const text = String(error.textContent || "");
  if (!text.includes("TrueNAS runtime: Call timeout")) return;
  error.textContent = text.replace(
    "TrueNAS runtime: Call timeout",
    "⚠ Aggregate TrueNAS runtime enrichment timed out; the raw TrueNAS API probe is healthy and this does not mark the platform down",
  );
}

function renderDashboard(data) {
  const root = ensureDashboard();
  if (!root) return;
  if (data?.probe_snapshot_source === "health-board") {
    // A new aggregate replaces earlier evidence, including an explicit
    // missing/timeout result. Raw /api/homelab/probes cannot erase it.
    lastConnectionMatrix = data?.connection_matrix?.rows
      ? data.connection_matrix
      : null;
    lastConnectionMeta = {
      state: data?.health_board_state || "unknown",
      ageSeconds: data?.health_board_age_seconds ?? null,
    };
  } else if (data?.connection_matrix?.rows) {
    lastConnectionMatrix = data.connection_matrix;
    lastConnectionMeta = { state: "fresh", ageSeconds: 0 };
  }
  if (data?.relay) lastRelay = data.relay;
  const model = progressModel(data);
  if (data !== lastPayload) captureStateChanges(model.rows);
  lastPayload = data;
  renderActivity(
    `${model.coverage.toFixed(1)}% rolling probe evidence · ${model.catalogObservable}/${model.catalogCount} catalog services with targets · ${model.catalogUnconfigured} unconfigured · ${model.unsampledPublic + model.unsampledInternal} slots rotating · ${model.counts.fail} failed · ${model.counts.expected} expected · ${model.counts.warn} warning`,
  );
  if (!root.open) {
    clarifyRuntimeTimeout(data);
    return;
  }
  const coverage = document.getElementById("probe-dashboard-coverage");
  const health = document.getElementById("probe-dashboard-health");
  const catalog = document.getElementById("probe-dashboard-catalog");
  const bar = document.getElementById("probe-dashboard-progress-bar");
  const warmup = document.getElementById("probe-dashboard-warmup");
  const scopes = document.getElementById("probe-dashboard-scopes");
  const connections = document.getElementById("probe-dashboard-connections");
  const latest = document.getElementById("probe-dashboard-latest");
  const previous = document.getElementById("probe-dashboard-previous");
  const unobserved = document.getElementById("probe-dashboard-unobserved");
  if (
    !coverage ||
    !health ||
    !bar ||
    !warmup ||
    !scopes ||
    !latest ||
    !previous ||
    !unobserved
  ) {
    return;
  }

  coverage.textContent = `${model.coverage.toFixed(1)}% evidence coverage · ${model.known}/${model.eligible} eligible probe slots`;
  health.textContent = `${model.healthyCoverage.toFixed(1)}% healthy coverage · ${model.healthy} healthy · ${model.counts.warn} warning · ${model.counts.fail} failed · ${model.counts.expected} expected (not active) · ${model.counts.stale} stale · ${model.counts.deadline} latest deadlines`;
  if (catalog) {
    const gap = model.gap;
    const outsideWave = model.unsampledPublic + model.unsampledInternal;
    catalog.textContent = `Catalogue ${model.catalogObservable}/${model.catalogCount} with configured public/LAN targets · ${model.catalogUnconfigured} without a target · ${outsideWave} eligible slots outside the current rotating wave · ${model.unknown} slots without fresh/retained evidence: ${gap.stale} stale, ${gap.deadline} deadline, ${gap.unobserved} unobserved (rotation counts may overlap; the gap categories do not) · ${model.disabledLanSlots} LAN slots disabled (excluded from denominator)`;
  }
  bar.innerHTML = progressBar(model);
  warmup.textContent = warmupText(data, model);
  scopes.innerHTML =
    scopeCard("public HTTPS", "🌐", model.publicScope) +
    scopeCard("LAN/TCP", "🏠", model.internalScope, relayNote(lastRelay));
  if (connections)
    replaceDisclosure(connections, connectionMatrixHtml(lastConnectionMatrix));

  const visibleRows = model.rows.filter(matchesOperatorFilter);
  const missingRows = new Set(model.gap.rows);
  const latestRows = visibleRows.filter(
    (row) => row?.probe_source === "origin" && !missingRows.has(row),
  );
  const previousRows = visibleRows.filter(
    (row) => row?.probe_source === "memory" && !missingRows.has(row),
  );
  const relay = document.getElementById("probe-dashboard-relay");
  if (relay) {
    replaceDisclosure(
      relay,
      lastRelay
        ? groupHtml(
            "Relayed by TrueNAS · via Relay",
            `Signed TrueNAS verdicts, not probes from this observer · ${relayNote(lastRelay)} · fresh under ${humanSeconds(finiteNumber(lastRelay.fresh_seconds, 900))}, older evidence is stale and never green.`,
            relayRows(lastRelay).filter(matchesOperatorFilter),
          )
        : "",
    );
  }
  replaceDisclosure(
    latest,
    groupHtml(
      "Latest rotating wave",
      "Rows with current evidence from the most recent bounded window.",
      latestRows,
    ),
  );
  replaceDisclosure(
    previous,
    groupHtml(
      "Retained previous evidence",
      "Last-known observations kept across rotating windows until cadence/staleness rules expire.",
      previousRows,
      true,
      true,
    ),
  );
  replaceDisclosure(
    unobserved,
    groupHtml(
      "Eligible without evidence",
      `${model.unknown} missing slots: ${model.gap.stale} stale, ${model.gap.deadline} deadline, ${model.gap.unobserved} not observed. A rotation estimate is not a guaranteed execution deadline.`,
      visibleRows.filter((row) => missingRows.has(row)),
      false,
      false,
    ),
  );
  renderActivity(
    `${cacheText(data)} · refresh ${finiteNumber(data?.refresh_elapsed_ms)} ms · showing ${visibleRows.length}/${model.rows.length} rows`,
  );
  clarifyRuntimeTimeout(data);
}

function installRuntimeTimeoutObserver() {
  const error = document.getElementById("truenas-platform-error");
  if (!error) return;
  const observer = new MutationObserver(() => {
    if (lastPayload) clarifyRuntimeTimeout(lastPayload);
  });
  observer.observe(error, {
    childList: true,
    characterData: true,
    subtree: true,
  });
}

export function installProbeFanoutDashboard() {
  ensureDashboard();
  installRuntimeTimeoutObserver();
  window.addEventListener(UPDATE_EVENT, (event) =>
    renderDashboard(event.detail || {}),
  );
  window.addEventListener(LOADING_EVENT, (event) => {
    const reason = event.detail?.reason;
    renderActivity(
      reason === "manual"
        ? "↻ Refreshing the probe snapshot; the server still respects its bounded scheduler and cache…"
        : "◌ Checking whether the next bounded rotating wave is due…",
    );
  });
  window.addEventListener(ERROR_EVENT, (event) => {
    if (event.detail?.code === "diagnostics_auth_required") {
      renderActivity(
        "🔒 Raw probe matrix protected; aggregate probe health remains visible. Use Refresh details only for operator-level raw evidence.",
      );
      return;
    }
    if (event.detail?.code === "probe_matrix_unavailable") {
      renderActivity(
        "◌ Raw probe matrix is not available on this deployment; aggregate probe health remains visible.",
      );
      return;
    }
    renderActivity(
      `⚠ Probe snapshot request failed: ${String(event.detail?.message || "unknown error")}`,
      true,
    );
  });
}
