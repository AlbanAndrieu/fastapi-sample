// The inventory is catalog intent, never the rotating probe sample. This
// page-scoped cache is cleared on invalidation or loss of diagnostics access.
const CONFIRMED = new Set(["ok", "warn", "fail", "scheduled"]);
const MAX_AGE_MS = 180000;
const canonicalId = (id) =>
  String(id || "")
    .replace(/^albandrieu_/, "")
    .replaceAll("_", "-");

function stateOf(check) {
  return check?.effective_state || check?.local_state || check?.state;
}

function confirmed(check) {
  if (
    !check ||
    check.skipped === true ||
    check.observation_stale === true ||
    check.probe_stale === true ||
    check.timed_out === true ||
    check.error_kind === "deadline"
  )
    return false;
  return (
    CONFIRMED.has(stateOf(check)) ||
    (!stateOf(check) && typeof check.reachable === "boolean")
  );
}

function catalogCheck(row) {
  const state = stateOf(row) || "unknown";
  return {
    ...row,
    service_id: row.id,
    // Synthesized hostnames are identity only, not navigable endpoints.
    url: row.url_derived || row.exposure_intent !== "public" ? null : row.url,
    reachable:
      row.direct_state && row.direct_probe_stale !== true
        ? row.reachable
        : null,
    local_state: row.local_state || state,
    effective_state: state,
  };
}

export function createServiceInventory() {
  let revision = null;
  let previous = new Map();
  return {
    clear() {
      revision = null;
      previous.clear();
    },
    reconcile(data, snapshot, now = Date.now()) {
      const currentRevision = snapshot?.catalog_revision;
      const routes = Array.isArray(snapshot?.homelab?.services)
        ? snapshot.homelab.services
        : [];
      const authoritative =
        snapshot?.state === "fresh" &&
        typeof currentRevision === "string" &&
        routes.length > 0;
      // Only a new authoritative catalog revision removes declared cards.
      if (authoritative && revision !== currentRevision) {
        previous = new Map();
        revision = currentRevision;
      }
      const next = new Map();
      const checks = data?.checks || {};
      for (const [key, check] of Object.entries(checks)) {
        const id = canonicalId(check.service_id || check.id || key);
        const old = previous.get(id);
        next.set(id, { key: old?.key || key, check, catalog: false });
      }
      for (const row of routes) {
        if (!row?.id) continue;
        const id = canonicalId(row.id);
        const existing = next.get(id);
        const last = previous.get(id);
        const projected = catalogCheck(row);
        // Keep integration-specific fields (e.g. Redis PING); use catalog
        // evidence for distinct routes which have no dedicated healthz check.
        const check = existing
          ? existing.check.probe === "redis-ping"
            ? {
                ...projected,
                ...existing.check,
                service_id: row.id,
                local_state:
                  existing.check.reachable === true
                    ? "ok"
                    : existing.check.reachable === false
                      ? "fail"
                      : projected.local_state,
                effective_state:
                  existing.check.reachable === true
                    ? "ok"
                    : existing.check.reachable === false
                      ? "fail"
                      : projected.effective_state,
              }
            : !confirmed(existing.check) && confirmed(projected)
              ? { ...existing.check, ...projected, service_id: row.id }
              : { ...projected, ...existing.check, service_id: row.id }
          : projected;
        next.set(id, {
          key: last?.key || existing?.key || row.id,
          check,
          catalog: true,
        });
      }
      for (const [id, old] of previous) {
        if (!next.has(id)) next.set(id, { ...old, missing: true });
      }
      const result = {};
      for (const [id, item] of next) {
        const old = previous.get(id);
        let check = item.check;
        let observedAt = old?.observedAt ?? null;
        const observed =
          !item.missing && snapshot?.state === "fresh" && confirmed(check);
        if (observed) {
          observedAt = now;
        } else if (
          old &&
          observedAt !== null &&
          now - observedAt <= MAX_AGE_MS
        ) {
          // Retain the actual previous verdict, not a fictional new sample.
          check = {
            ...check,
            ...old.check,
            observation_stale: true,
            retained_card: true,
            warning:
              "Last known service verdict; current observation is missing",
          };
        } else if (!old && snapshot?.state !== "fresh" && confirmed(check)) {
          // A cached first paint is historical, not a fresh observation.
          const age = Number(snapshot?.age_seconds);
          if (
            snapshot?.age_seconds != null &&
            Number.isFinite(age) &&
            age >= 0 &&
            age * 1000 <= MAX_AGE_MS
          ) {
            observedAt = now - age * 1000;
            check = {
              ...check,
              observation_stale: true,
              retained_card: true,
              warning: "Last known service verdict; cached snapshot",
            };
          } else {
            check = {
              ...check,
              reachable: null,
              local_state: "unknown",
              effective_state: "unknown",
              observation_stale: true,
            };
          }
        } else if (
          item.missing ||
          check.observation_stale === true ||
          check.probe_stale === true
        ) {
          // Keep the card after retention expires; expire its verdict.
          check = {
            service_id: check.service_id || id,
            name: check.name,
            url: check.url,
            local_state: "unknown",
            effective_state: "unknown",
            reachable: null,
            observation_stale: true,
            warning: "Current observation unavailable",
          };
        }
        next.set(id, { ...item, check, observedAt });
        result[item.key] = check;
      }
      previous = next;
      return { ...data, checks: result };
    },
  };
}

export function healthRowsSignature(checks) {
  return JSON.stringify(
    Object.keys(checks)
      .sort()
      .map((key) => {
        const check = checks[key] || {};
        return [
          key,
          check.name,
          check.display_label,
          check.service_id,
          check.reachable,
          check.api_reachable,
          check.status_confirmed,
          check.state,
          check.tunnel_count,
          check.healthy_tunnels,
          check.inactive_tunnels,
          check.degraded_or_down_tunnels,
          check.local_state,
          check.dependency_state,
          check.effective_state,
          check.risk_state,
          check.risk_reasons,
          check.exposure?.state,
          check.exposure?.risk_state,
          check.http_status,
          check.skipped,
          check.warning,
          check.error_kind,
          check.stage,
          check.error,
          check.path,
          check.host,
          check.port,
          check.url,
          check.tls_trusted,
          check.dependency_detail,
          check.retained_card,
          check.observation_stale,
        ];
      }),
  );
}
