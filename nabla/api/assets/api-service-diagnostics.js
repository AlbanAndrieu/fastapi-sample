import { fetchHealthBoard } from "./api-health-board.js";
import { exposurePolicyPresentation } from "./api-service-exposure-policy.js";
import {
  installServiceFilter,
  refreshServiceFilter,
} from "./api-service-filter.js";
import {
  expectedAnonymousAuth,
  expectedHttpFailure,
  firstObservedCheck,
  httpObservationTone,
} from "./api-service-http-auth.js";

const PROBE_ICONS = {
  http: "🌐",
  tls: "🔒",
  tcp: "🔌",
  api: "⚙️",
  websocket: "↔️",
  cloudflare: "☁️",
  access: "🛡️",
  "service-token": "🔑",
  metrics: "📊",
  policy: "🛡️",
};

let latestSnapshot = null;
let refreshScheduled = false;
let decorating = false;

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

function urlOf(check) {
  const aliases = Array.isArray(check?.aliases_probed)
    ? check.aliases_probed
    : [];
  const candidates = [
    check?.tunnel_url,
    check?.tunnelUrl,
    check?.href,
    check?.url,
    ...aliases,
  ];
  for (const value of candidates) {
    if (value && String(value).trim()) return String(value).trim();
  }
  return "";
}

export function checkMatchesRow(check, row) {
  if (!check || !row) return false;

  const key = normalize(row.dataset.serviceKey);
  const topologyId = normalize(row.dataset.topologyId).split("/").at(-1);
  const canonicalKey = key.replace(/^albandrieu_/, "").replaceAll("_", "-");
  const rowHost = hostOf(row.dataset.serviceUrl);
  const ids = [check.service_id, check.serviceId, check.id]
    .map(normalize)
    .filter(Boolean);
  const aliases = Array.isArray(check.aliases_probed)
    ? check.aliases_probed
    : [];
  const hosts = [check.url, check.tunnel_url, check.tunnelUrl, ...aliases]
    .map(hostOf)
    .filter(Boolean);

  if (ids.length) {
    return ids.some((id) =>
      [key, canonicalKey, topologyId].filter(Boolean).includes(id),
    );
  }
  return Boolean(
    rowHost &&
      !/^\d+\.\d+\.\d+\.\d+$/.test(rowHost) &&
      !rowHost.includes(":") &&
      hosts.includes(rowHost),
  );
}

function findCheck(checks, row) {
  if (!checks || !row) return null;
  const key = row.dataset.serviceKey;
  if (key && checks[key]) return checks[key];
  const values = Object.values(checks);
  const known = values.find(
    (check) =>
      (check?.id || check?.service_id || check?.serviceId) &&
      checkMatchesRow(check, row),
  );
  if (known) return known;
  const matches = values.filter((check) => checkMatchesRow(check, row));
  return matches.length === 1 ? matches[0] : null;
}

function normalizedPolicy(check) {
  const policy = normalize(check?.policy_status);
  if (["ok", "warn", "fail", "unknown"].includes(policy)) return policy;
  return "unknown";
}

function reachabilityTone(check) {
  if (!check) return "unknown";
  if (check.skipped === true) return "neutral";
  if (check.reachable === false) return "fail";
  if (check.reachable == null) return "unknown";

  const status = Number(check.http_status);
  if (!Number.isFinite(status)) {
    return check.reachable === true ? "ok" : "unknown";
  }
  if (status >= 200 && status < 400) return "ok";
  if (status >= 500) return "fail";
  return "warn";
}

function evidenceMetadata(check) {
  if (!check) return "";
  const parts = [];
  if (check.elapsed_ms != null) parts.push(`latency=${check.elapsed_ms}ms`);
  const age = check.cache_age_seconds ?? check.age_seconds;
  if (age != null) parts.push(`age=${age}s`);
  const cache = check.cache_layer ?? (check.cached === true ? "yes" : null);
  if (cache) parts.push(`cache=${cache}`);
  if (check.stale === true) parts.push("stale");
  if (check.refreshing === true) parts.push("refreshing");
  if (check.confirmed === false || check.unconfirmed === true) {
    parts.push("status=unconfirmed");
  }
  if (check.vantage_point) parts.push(`vantage=${check.vantage_point}`);
  if (check.failure_stage) parts.push(`stage=${check.failure_stage}`);
  if (check.error_kind) parts.push(`error=${check.error_kind}`);
  if (check.credential_mode) parts.push(`credential=${check.credential_mode}`);
  if (check.last_success_at)
    parts.push(`last-success=${check.last_success_at}`);
  return parts.length ? ` · ${parts.join(" · ")}` : "";
}

function probeBadge(
  kind,
  tone,
  label,
  detail,
  evidence = null,
  { disabled = false } = {},
) {
  const metricsHref =
    !disabled && kind === "metrics"
      ? String(evidence?.metrics_url || "").trim()
      : "";
  const linkedMetrics = /^https?:\/\//i.test(metricsHref);
  const badge = document.createElement(linkedMetrics ? "a" : "span");
  badge.className = `service-probe service-probe--${disabled ? "neutral" : tone}`;
  badge.dataset.probeKind = kind;
  if (!disabled && ["http", "tls", "api", "websocket"].includes(kind)) {
    const target = evidence?.observed_probe_url || evidence?.url;
    try {
      const url = new URL(target);
      if (
        ["http:", "https:"].includes(url.protocol) &&
        !url.username &&
        !url.password
      ) {
        url.search = "";
        url.hash = "";
        badge.dataset.probeHref = url.href;
      }
    } catch {
      // A host/port alone does not establish a navigable read-only URL.
    }
  }
  if (disabled) {
    badge.dataset.probeDisabled = "true";
    badge.setAttribute("aria-disabled", "true");
  }
  const description = `${detail || label}${evidenceMetadata(evidence)}`;
  badge.title = description;
  badge.setAttribute("aria-label", description);
  if (linkedMetrics) {
    badge.href = metricsHref;
    badge.target = "_blank";
    badge.rel = "noopener noreferrer";
    badge.style.cursor = "pointer";
    badge.style.textDecoration = "none";
  }

  const icon = document.createElement("span");
  icon.className = "service-probe-icon";
  icon.setAttribute("aria-hidden", "true");
  icon.textContent = PROBE_ICONS[kind] || "•";

  const text = document.createElement("span");
  text.className = "service-probe-label";
  text.textContent = label;
  badge.append(icon, text);
  return badge;
}

function httpDetail(check, suffix) {
  if (check.reachable === true) {
    return `HTTP probe reached the target${suffix}`;
  }
  const expected = expectedHttpFailure(check);
  if (expected) {
    const error = check.error ? ` · ${check.error}` : "";
    return `${expected.detail}${error}`;
  }
  if (check.reachable === false) {
    const error = check.error ? `: ${check.error}` : "";
    return `HTTP probe could not reach the target${error}`;
  }
  const warning = check.warning ? `: ${check.warning}` : "";
  return `HTTP probe result is not confirmed${warning}`;
}

function addHttpEvidence(
  target,
  check,
  kinds,
  { privateS3 = false, serviceId = "" } = {},
) {
  if (!check) return;
  const url = urlOf(check);
  const probe = normalize(check.probe);
  const hasHttp =
    /^https?:\/\//i.test(url) ||
    check.http_status != null ||
    probe.includes("http");
  if (!hasHttp) return;

  const status = Number(check.http_status);
  const hasStatus = Number.isFinite(status) && status > 0;
  const expectedAuth = expectedAnonymousAuth(serviceId, check);
  const unsignedS3 = privateS3 && (status === 401 || status === 403);
  const privateBlocked = privateS3 && check.reachable === false;
  const label = expectedAuth
    ? expectedAuth.label
    : unsignedS3
      ? `S3 Auth ${status}`
      : privateBlocked
        ? "Private S3"
        : hasStatus
          ? `HTTP ${status}`
          : "HTTP";
  const suffix = hasStatus ? ` with status ${status}` : "";
  const detail = expectedAuth
    ? expectedAuth.detail
    : privateS3
      ? "Private S3 API: anonymous HTTP is not a functional S3 health test. " +
        "A signed S3 request from the LAN is needed. " +
        "This badge does not certify the origin or the public ingress policy."
      : httpDetail(check, suffix);
  target.appendChild(
    probeBadge(
      "http",
      expectedAuth
        ? "info"
        : privateS3
          ? "unknown"
          : httpObservationTone(check, serviceId),
      label,
      detail,
      check,
    ),
  );
  kinds.add("http");
}

function addTlsEvidence(target, check, kinds) {
  if (!check) return;
  const aliases = Array.isArray(check.aliases_probed)
    ? check.aliases_probed
    : [];
  const hasHttps =
    /^https:\/\//i.test(urlOf(check)) ||
    aliases.some((value) => /^https:\/\//i.test(String(value)));
  if (!hasHttps) return;

  let tone = "unknown";
  let detail = "HTTPS target exists but TLS trust was not confirmed";
  if (check.skipped === true) {
    tone = "neutral";
    detail = "TLS validation was intentionally skipped from this vantage point";
  } else if (check.tls_trusted === true) {
    tone = "ok";
    detail = "HTTPS certificate chain and hostname were validated";
  } else if (check.tls_trusted === false) {
    tone = "fail";
    detail = "HTTPS certificate validation failed";
  }

  target.appendChild(probeBadge("tls", tone, "TLS", detail, check));
  kinds.add("tls");
}

function addTcpEvidence(target, check, kinds) {
  if (!check) return;
  const probe = normalize(check.probe);
  const protocol = normalize(check.protocol);
  const url = urlOf(check);
  const hasTcp =
    probe.includes("tcp") ||
    protocol === "tcp" ||
    Boolean(check.host && check.port != null && !/^https?:\/\//i.test(url));
  if (!hasTcp) return;

  const endpoint =
    check.host && check.port != null ? ` ${check.host}:${check.port}` : "";
  const error = check.error ? `: ${check.error}` : "";
  target.appendChild(
    probeBadge(
      "tcp",
      reachabilityTone(check),
      "TCP",
      `TCP connectivity probe${endpoint}${error}`,
      check,
    ),
  );
  kinds.add("tcp");
}

// Inspect the actual read-only HTTP target, not a site's root or guessed URLs.
export function isApiProbe(check) {
  const probe = normalize(check?.probe);
  if (/api|websocket|openid|redis-ping/.test(probe)) return true;
  let path = String(
    check?.path || (!check?.observed_probe_url && check?.probe_path) || "",
  );
  if (!path) {
    try {
      path = new URL(
        check?.observed_probe_url || check?.url || check?.tunnel_url,
      ).pathname;
    } catch {
      path = String(check?.probe_path || "");
    }
  }
  return /(?:^|\/)(?:api|v[1-9]\d*)(?:\/|$)|\/\.well-known\/openid-configuration(?:$|\/)/i.test(
    path,
  );
}

function addApiEvidence(target, key, check, kinds) {
  if (!check) return;
  const probe = normalize(check.probe);
  const path = String(check.path || check.probe_path || "");
  if (check.skipped === true) return;
  if (check.api_probe_state && check.api_probe_url) {
    const tone =
      check.probe_stale === true || check.timed_out === true
        ? "unknown"
        : check.api_probe_state;
    target.appendChild(
      probeBadge(
        "api",
        tone,
        "API",
        `Declared LAN API GET · HTTP ${check.api_http_status || "unconfirmed"}; authentication and functional readiness are separate`,
        { ...check, observed_probe_url: check.api_probe_url },
      ),
    );
    kinds.add("api");
    return;
  }
  if (!isApiProbe(check)) return;
  if (check.probe === "redis-ping") {
    target.appendChild(
      probeBadge(
        "api",
        check.reachable === true
          ? "ok"
          : check.reachable === false
            ? "fail"
            : "unknown",
        "API",
        "Native Redis PING/RESP; Redis is not an HTTP API",
        check,
      ),
    );
    kinds.add("api");
    return;
  }
  if (
    !check.probe &&
    !check.observed_probe_url &&
    !Number(check.http_status) &&
    !check.error &&
    !check.failure_stage
  ) {
    target.appendChild(
      probeBadge("api", "neutral", "API", "Declared API endpoint; not sampled"),
    );
    kinds.add("api");
    return;
  }

  const detail = `Read-only API endpoint evidence${path ? ` via ${path}` : ""}; connectivity does not certify authentication`;
  target.appendChild(
    probeBadge(
      "api",
      check.origin_reached === false || check.probe_stale === true
        ? "unknown"
        : Number(check.http_status) >= 200 && Number(check.http_status) < 300
          ? "ok"
          : [401, 403].includes(Number(check.http_status))
            ? "expected"
            : Number(check.http_status) >= 500 || check.reachable === false
              ? "fail"
              : "unknown",
      "API",
      detail,
      check,
    ),
  );
  kinds.add("api");

  const hasWebsocket =
    probe.includes("websocket") || String(key || "") === "truenas_api";
  if (!hasWebsocket) return;
  target.appendChild(
    probeBadge(
      "websocket",
      reachabilityTone(check),
      "WS",
      "WebSocket API connectivity evidence",
      check,
    ),
  );
  kinds.add("websocket");
}

function cloudflareControlPlane(snapshot) {
  const check = snapshot?.healthz?.checks?.cloudflare || null;
  return {
    check,
    confirmed:
      check?.api_reachable === true && check?.status_confirmed === true,
  };
}

function tunnelEvidence(exposure) {
  const expected = exposure.tunnel_secure === true;
  const observed = exposure.cloudflare_tunnel_observed;
  if (expected && observed === true) {
    return ["ok", "Cloudflare Tunnel is expected and observed"];
  }
  if (expected && observed === false) {
    return ["fail", "Cloudflare Tunnel is expected but was not observed"];
  }
  if (exposure.tunnel_secure === false && observed === true) {
    return [
      "warn",
      "Cloudflare Tunnel was observed although direct exposure is declared",
    ];
  }
  if (exposure.tunnel_secure === false) {
    return [
      "neutral",
      "Cloudflare Tunnel is not required by the declared exposure policy",
    ];
  }
  return ["unknown", "Cloudflare Tunnel evidence is not confirmed"];
}

function accessEvidence(exposure) {
  const policyCount = exposure.cloudflare_access_policy_count;
  const hasCount = Number.isFinite(policyCount);
  let tone = "unknown";
  if (exposure.cloudflare_default_deny === true && policyCount > 0) {
    tone = "ok";
  } else if (exposure.cloudflare_default_deny === true && policyCount === 0) {
    tone = "fail";
  } else if (hasCount) {
    tone = policyCount > 0 ? "ok" : "warn";
  }

  const countDetail = hasCount
    ? ` · ${policyCount} ${policyCount === 1 ? "policy" : "policies"}`
    : "";
  return [
    tone,
    `Cloudflare Access Default-Deny=${String(exposure.cloudflare_default_deny)}${countDetail}`,
  ];
}

function addCloudflareEvidence(target, exposure, kinds, snapshot) {
  if (!exposure) return;
  if (
    exposure.external_hosted === true &&
    exposure.cloudflare_tunnel_observed !== true
  ) {
    for (const kind of ["cloudflare", "access", "service-token"]) {
      const badge = probeBadge(
        kind,
        "neutral",
        kind,
        "Not applicable: hosted outside the homelab; no declared Tunnel or Access requirement",
        null,
        { disabled: true },
      );
      badge.dataset.probeNotApplicable = "true";
      target.appendChild(badge);
      kinds.add(kind);
    }
    return;
  }
  const hasTunnel =
    exposure.tunnel_secure != null ||
    exposure.cloudflare_tunnel_observed != null ||
    exposure.cloudflare_default_deny != null ||
    exposure.cloudflare_access_policy_count != null;
  if (!hasTunnel) return;

  const control = cloudflareControlPlane(snapshot);
  const controlReason =
    control.check?.error ||
    control.check?.warning ||
    "Cloudflare read-only control-plane API is not currently confirmed";

  if (!control.confirmed) {
    target.appendChild(
      probeBadge(
        "cloudflare",
        "neutral",
        "Tunnel",
        `Disabled: Tunnel inventory cannot be verified because the Cloudflare API control plane is unavailable or unconfirmed. ${controlReason}`,
        control.check,
        { disabled: true },
      ),
    );
    kinds.add("cloudflare");

    if (
      exposure.cloudflare_default_deny != null ||
      Number.isFinite(exposure.cloudflare_access_policy_count)
    ) {
      target.appendChild(
        probeBadge(
          "access",
          "neutral",
          "Access",
          `Disabled: Access application/policy inventory requires confirmed Cloudflare API evidence. ${controlReason}`,
          control.check,
          { disabled: true },
        ),
      );
      kinds.add("access");
    }
  } else {
    const [tunnelTone, tunnelDetail] = tunnelEvidence(exposure);
    target.appendChild(
      probeBadge("cloudflare", tunnelTone, "Tunnel", tunnelDetail, exposure),
    );
    kinds.add("cloudflare");

    const hasAccess =
      exposure.cloudflare_default_deny != null ||
      Number.isFinite(exposure.cloudflare_access_policy_count);
    if (hasAccess) {
      const [accessTone, accessDetail] = accessEvidence(exposure);
      target.appendChild(
        probeBadge("access", accessTone, "Access", accessDetail, exposure),
      );
      kinds.add("access");
    }
  }

  // Service Auth is an independent live edge proof. Keep it visible even when
  // read-only control-plane inventory is temporarily unavailable.
  if (exposure.cloudflare_service_auth_attempted !== true) return;
  const passed = exposure.cloudflare_service_token_access_passed;
  const httpStatus = Number(exposure.cloudflare_service_token_http_status);
  const statusLabel = Number.isFinite(httpStatus) ? ` ${httpStatus}` : "";
  let tone = "unknown";
  if (passed === true) tone = "ok";
  else if (passed === false) tone = "fail";

  const result =
    passed === true
      ? "authenticated successfully"
      : passed === false
        ? "authentication failed"
        : "result is unknown";
  target.appendChild(
    probeBadge(
      "service-token",
      tone,
      `Token${statusLabel}`,
      `Cloudflare Access Service Token ${result}${statusLabel ? ` · HTTP${statusLabel}` : ""}`,
      exposure,
    ),
  );
  kinds.add("service-token");
}

function metricTone(check) {
  if (!check) return null;
  const values = [
    check.prometheus_up,
    check.metrics_up,
    check.telemetry_available,
    check.metrics_available,
  ];
  if (values.some((value) => value === true)) return "ok";
  if (values.some((value) => value === false)) return "fail";
  const source = normalize(
    [check.source, check.metric_source, check.telemetry_source]
      .filter(Boolean)
      .join(" "),
  );
  return source.includes("prometheus") ? "unknown" : null;
}

function addMetricEvidence(target, check, kinds) {
  const tone = metricTone(check);
  if (!tone) return;

  let detail =
    "Prometheus metrics source is declared but current evidence is unknown";
  if (tone === "ok") detail = "Prometheus metrics endpoint is available";
  else if (tone === "fail") {
    detail = "Prometheus metrics endpoint reports unavailable";
  }
  const metricsStatus = Number(check?.metrics_http_status);
  if (Number.isFinite(metricsStatus)) detail += ` · HTTP ${metricsStatus}`;
  target.appendChild(probeBadge("metrics", tone, "Prometheus", detail, check));
  kinds.add("metrics");
}

function setExposureMetadata(row, exposure, verdict = null) {
  if (!exposure) {
    row.dataset.exposurePolicy = "unobserved";
    row.dataset.exposureScope = "unobserved";
    row.dataset.exposureMode = "unobserved";
    row.dataset.exposureVerdict = "unknown";
    row.dataset.exposureSummary = "Exposure policy not verified";
    return;
  }

  row.dataset.exposurePolicy = verdict?.state || normalizedPolicy(exposure);
  row.dataset.exposureVerdict = verdict?.state || "unknown";
  row.dataset.exposureSummary =
    verdict?.summary || "Exposure policy not verified";
  if (exposure.external === true) row.dataset.exposureScope = "external";
  else if (exposure.external === false) row.dataset.exposureScope = "internal";
  else row.dataset.exposureScope = "unknown";

  if (exposure.external_hosted === true) {
    row.dataset.exposureMode = "external-hosted";
  } else if (exposure.tunnel_secure === true) {
    row.dataset.exposureMode = "cloudflare";
  } else if (exposure.tunnel_secure === false) {
    row.dataset.exposureMode = "direct";
  } else {
    row.dataset.exposureMode = "unknown";
  }
}

function garageExposureForFilter(snapshot, row, observedExposure) {
  const id = String(row.dataset.serviceKey || "");
  if (!["garage", "garage-admin", "garage-webui"].includes(id)) {
    return observedExposure;
  }
  const entries = snapshot?.homelab?.services;
  if (!Array.isArray(entries)) return observedExposure;
  const declared = entries.find((entry) => entry?.id === id);
  const intent = declared?.exposure_intent;
  if (intent !== "internal" && intent !== "public") return observedExposure;
  return {
    ...(observedExposure || {}),
    external: intent === "public",
    // Declared privacy never certifies compliant outside-in routing.
    policy_status:
      declared.unexpected_tunnel_route === true
        ? "warn"
        : observedExposure?.policy_status || "unknown",
  };
}

function decorateRow(row, snapshot) {
  const healthChecks = snapshot?.healthz?.checks || {};
  const homelabChecks = snapshot?.homelab?.checks || {};
  const sickzChecks = snapshot?.sickz?.checks || {};
  const key = row.dataset.serviceKey || "";
  const health =
    findCheck(healthChecks, row) || findCheck(homelabChecks, row) || null;
  const observedExposure = findCheck(sickzChecks, row);
  // Use a canonical ID for catalogue declarations: shared TrueNAS IP
  // addresses cannot be used to infer another service's privacy intent.
  const routeId = String(row.dataset.topologyId || row.dataset.serviceKey || "")
    .replace(/^albandrieu_/, "")
    .replaceAll("_", "-")
    .split("/")
    .at(-1);
  const rowId = routeId === "keycloak-ui" ? "keycloak" : routeId;
  const declared = (
    Array.isArray(snapshot?.homelab?.services) ? snapshot.homelab.services : []
  ).find((entry) => entry?.id === rowId);
  // A catalog declaration may explain intent but never certify security.
  // Catalogue V2 rows carry exposure_intent instead of the legacy boolean.
  const intent = declared?.exposure_intent;
  const declaredExternal =
    typeof declared?.external === "boolean"
      ? declared.external
      : intent === "internal"
        ? false
        : intent === "public"
          ? true
          : null;
  const declaredExposure =
    declaredExternal !== null
      ? {
          external: declaredExternal,
          external_hosted: declared.external_hosted === true,
          tunnel_secure: declared.tunnel_secure,
          policy_status: "unknown",
          // V2 synthesizes a URL when no hostname is declared.
          public_route: declared.url_derived !== true,
        }
      : null;
  const reconciledExposure = declared?.exposure;
  const providerEvidence = reconciledExposure?.observed;
  const liveExposure =
    observedExposure?.skipped === true ? null : observedExposure;
  const exposure =
    declaredExposure || providerEvidence || liveExposure
      ? {
          ...declaredExposure,
          ...providerEvidence,
          ...liveExposure,
          external: liveExposure?.external ?? declaredExternal,
          external_hosted:
            declared?.external_hosted === true ||
            liveExposure?.external_hosted === true,
          tunnel_secure: liveExposure?.tunnel_secure ?? declared?.tunnel_secure,
          // A LAN control-plane match is not outside-in policy enforcement.
          control_plane_match: reconciledExposure?.state === "match",
          control_plane_reasons: reconciledExposure?.reasons || [],
        }
      : observedExposure;
  const primary = row.querySelector(".health-row-primary");
  if (!primary) return;

  const effectiveExposure = garageExposureForFilter(snapshot, row, exposure);
  const control = cloudflareControlPlane(snapshot);
  // Never certify private ingress from a stale board snapshot.
  const policyEvidence =
    snapshot?.state === "stale" && effectiveExposure
      ? { ...effectiveExposure, stale: true }
      : effectiveExposure;
  const verdict = exposurePolicyPresentation(policyEvidence, {
    cloudflareConfirmed: control.confirmed,
  });
  setExposureMetadata(row, effectiveExposure, verdict);
  row.dataset.declaredProtocol = declared?.protocol || "";
  row.dataset.declaredApi = declared?.api_declared === true ? "true" : "";
  row.dataset.internalProbeExecution = declared?.internal_probe_execution || "";
  row.dataset.externalHosted = String(declared?.external_hosted === true);

  const kinds = new Set();
  const strip = document.createElement("div");
  strip.className = "service-probe-strip";
  strip.setAttribute("aria-label", "Probe evidence");

  // Same priority as api-http-probe-status: one evidence, one HTTP tone. A
  // catalogue entry for another hostname must not speak for this endpoint.
  const rowHost = hostOf(row.dataset.serviceUrl);
  const declaredHere =
    rowHost && hostOf(declared?.url) && hostOf(declared.url) !== rowHost
      ? null
      : declared;
  const mainEvidence = firstObservedCheck(health, declaredHere, exposure);
  const httpEvidence = firstObservedCheck(
    findCheck(snapshot?.homelab?.public_probe_results, row),
    mainEvidence,
  );
  const vercel =
    declared?.external_hosted === true &&
    ["site-alban", "site-bababou"].includes(rowId);
  row.dataset.externalProvider = vercel ? "vercel" : "";
  const sample = httpEvidence?.provider_status;
  const observed = Date.parse(sample?.observed_at || "");
  const fresh =
    Number.isFinite(observed) &&
    Date.now() >= observed &&
    Date.now() - observed <= 600000;
  const indicators = ["none", "minor", "major", "critical", "maintenance"];
  row.dataset.providerStatus =
    vercel && fresh && indicators.includes(sample?.indicator)
      ? sample.indicator
      : "unknown";
  row.dataset.providerStatusObservedAt =
    vercel && Number.isFinite(observed) ? new Date(observed).toISOString() : "";
  addHttpEvidence(strip, httpEvidence, kinds, {
    serviceId: rowId,
    privateS3: rowId === "garage" && effectiveExposure?.external === false,
  });
  // Exposure metadata is not the HTTPS observation (and often has no URL).
  // Use the actual public TLS/HTTP sample, including externally hosted sites.
  addTlsEvidence(strip, httpEvidence || declaredHere || exposure, kinds);
  addTcpEvidence(strip, mainEvidence, kinds);
  addApiEvidence(
    strip,
    key,
    [
      findCheck(snapshot?.homelab?.internal_services, row),
      httpEvidence,
      mainEvidence,
      health,
      declaredHere,
    ].find(
      (candidate) =>
        candidate?.skipped !== true &&
        (candidate?.api_probe_url || isApiProbe(candidate)),
    ),
    kinds,
  );
  if (!kinds.has("api") && declared?.api_declared === true) {
    strip.appendChild(
      probeBadge(
        "api",
        "neutral",
        "API",
        "API declared; functional application probe not sampled. TCP and anonymous authorization responses do not prove API readiness.",
      ),
    );
    kinds.add("api");
  }
  addCloudflareEvidence(strip, exposure, kinds, snapshot);
  addMetricEvidence(strip, health, kinds);

  // Exposure is a security policy verdict from /sickz, not a
  // duplicate service-availability check or an invented LAN probe.
  // Keep the existing policy probe kind for saved filters and contracts.
  const policyDetail = [
    verdict.summary,
    verdict.detail,
    observedExposure?.security_policy_detail ||
      observedExposure?.policy_detail ||
      "",
  ]
    .filter(Boolean)
    .join(" · ");
  strip.appendChild(
    probeBadge(
      "policy",
      verdict.tone,
      verdict.label,
      policyDetail,
      observedExposure,
    ),
  );
  kinds.add("policy");

  row.dataset.probeKinds = [...kinds].join(" ");
  if (strip.children.length) {
    const heading = document.createElement("div");
    heading.className = "service-probe-heading";
    const name = document.createElement("strong");
    name.textContent = "Diagnostic path";
    const count = document.createElement("span");
    const enabled = [...strip.children].filter(
      (badge) => badge.dataset.probeDisabled !== "true",
    ).length;
    count.textContent = `${enabled} enabled / ${strip.children.length} signals`;
    heading.append(name, count);
    strip.prepend(heading);
  }
  const signature = strip.textContent + strip.innerHTML;
  const existing = primary.querySelector(":scope > .service-probe-strip");
  if (existing?.dataset.signature === signature) return;
  strip.dataset.signature = signature;
  if (existing) {
    // Keep badges other decorators own (DNS…) until they refresh them.
    strip.prepend(
      ...existing.querySelectorAll(":scope > [data-operator-probe]"),
    );
    // Decorators own these badges' status: keep their last state in place.
    for (const kind of ["http", "cloudflare"]) {
      if (kind === "cloudflare" && exposure?.external_hosted === true) continue;
      const owned = existing.querySelector(
        `:scope > [data-probe-kind="${kind}"]`,
      );
      if (owned)
        strip
          .querySelector(`:scope > [data-probe-kind="${kind}"]`)
          ?.replaceWith(owned);
    }
    if (strip.children.length > 0) existing.replaceWith(strip);
    else existing.remove();
  } else if (strip.children.length > 0) primary.appendChild(strip);
}

async function decorateRows() {
  if (decorating) return;
  decorating = true;
  try {
    latestSnapshot = await fetchHealthBoard().catch(() => latestSnapshot);
    if (latestSnapshot) {
      const rows = document.querySelectorAll(
        ".health-row[data-service-filter-target]",
      );
      for (const row of rows) decorateRow(row, latestSnapshot);
    }
    refreshServiceFilter();
  } finally {
    decorating = false;
  }
}

function scheduleRefresh(records) {
  // The board contains many badges, timers and drawers. Decorating a badge
  // must not re-run the whole service reconciliation and issue another
  // service-filter-changed notification. Observe only row topology changes.
  if (
    Array.isArray(records) &&
    !records.some((record) => {
      const nodes = [...record.addedNodes, ...record.removedNodes];
      return nodes.some(
        (node) =>
          node.nodeType === 1 &&
          (node.matches?.("[data-service-filter-target]") ||
            node.querySelector?.("[data-service-filter-target]")),
      );
    })
  )
    return;
  if (refreshScheduled) return;
  refreshScheduled = true;
  window.requestAnimationFrame(() => {
    refreshScheduled = false;
    decorateRows();
  });
}

export function installServiceDiagnostics() {
  installServiceFilter();
  const board = document.getElementById("health-board");
  if (board) {
    const observer = new MutationObserver(scheduleRefresh);
    observer.observe(board, { childList: true, subtree: true });
  }
  document.addEventListener("health-board-refreshed", scheduleRefresh);
  scheduleRefresh();
}
