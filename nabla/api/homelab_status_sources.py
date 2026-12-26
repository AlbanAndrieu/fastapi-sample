"""Status evidence declared by the catalog for entities without an HTTP probe.

nabla-compose annotates such entities with ``albandrieu.com/status-source``:

- ``prometheus:<job>``: ``up{job="<job>"}`` (every target up = ok, any down = fail);
- ``gatus:<service id>``: last results of the Gatus monitors labelled ``nabla_service_id``
    (every monitor passing = ok, any failing = fail), e.g. a site, a router or a VM
    that only Gatus reaches; reachability, not workload health;
- ``crowdsec-bouncer:<name>``: LAPI pulls in the last 15 min (``cs_lapi_bouncer_requests_total``),
    e.g. a Cloudflare Worker bouncer with no local metrics endpoint;
- ``truenas-app:<app>``: TrueNAS App state from the runtime snapshot;
- ``truenas:docker``: the TrueNAS App runtime (Docker) runs at least one App;
- ``job``: scheduled or on-demand job, idle between runs, never counted as unconfirmed.

Only rows still ``unknown`` are filled: a real probe always wins. Entities labelled
planned, disabled or retired are skipped.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from nabla.api.homelab_runtime_models import TrueNASRuntimeSnapshot
from nabla.api.homelab_service_health import in_night_window, observation_clock
from nabla.api.prometheus_query import query_vector, sample_value
from nabla.settings.observability import HomelabPrometheusSettings

logger = logging.getLogger(__name__)

STATUS_SOURCE_ANNOTATION = "albandrieu.com/status-source"
OPERATIONAL_STATE_LABEL = "albandrieu.com/operational-state"
OPERATIONAL_SCHEDULE_LABEL = "albandrieu.com/operational-schedule"
# A planned, disabled or retired entity is not deployed: its source (often an exporter at up=0) is not an outage.
_NOT_RUNNING = frozenset({"planned", "disabled", "retired"})
_SOURCE_RE = re.compile(r"^(?:(prometheus|gatus|crowdsec-bouncer|truenas-app):([A-Za-z0-9_.-]{1,80})|truenas:docker|job)$")


def status_sources(raw_catalog: dict[str, Any] | None) -> dict[str, dict[str, str]]:
    """Map entity name -> declared status source; malformed values are ignored."""
    result: dict[str, dict[str, str]] = {}
    for entity in (raw_catalog or {}).get("entities") or []:
        metadata = entity.get("metadata") if isinstance(entity, dict) else None
        if not isinstance(metadata, dict) or not isinstance(metadata.get("name"), str):
            continue
        value = str((metadata.get("annotations") or {}).get(STATUS_SOURCE_ANNOTATION) or "").strip()
        # For Kubernetes, use the existing canonical Gatus monitor declaration
        # rather than maintaining a second per-service registry. It proves
        # readiness/reachability, never Kubernetes replica counts.
        extension = entity.get("x-nabla") or {}
        telemetry = extension.get("telemetry") or {}
        binding = extension.get("runtime") or {}
        if not value and binding.get("provider") == "kubernetes" and isinstance(telemetry.get("gatusMonitorIds"), list) and metadata["name"] in telemetry["gatusMonitorIds"]:
            value = f"gatus:{metadata['name']}"
        match = _SOURCE_RE.fullmatch(value)
        if not match:
            continue
        if value != "job" and str((metadata.get("labels") or {}).get(OPERATIONAL_STATE_LABEL) or "").strip().lower() in _NOT_RUNNING:
            continue
        kind, target = (match.group(1), match.group(2)) if match.group(1) else (value, "")
        result[metadata["name"]] = {
            "kind": kind,
            "target": target,
            "entity_ref": str(entity.get("entityRef") or ""),
            "name": str(metadata.get("title") or metadata["name"]),
        }
    return result


def apply_catalog_lifecycle(
    rows: list[dict[str, Any]],
    raw_catalog: dict[str, Any] | None,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """A planned/disabled entity that does not answer is not deployed; a night App off-window is scheduled.

    Same rules as ``mark_not_deployed`` and ``mark_scheduled_off_window``, which only
    see exposed routes: this covers runtime-only entities (a stopped TrueNAS App
    without a hostname).
    """
    lifecycle: dict[str, str] = {}
    night: dict[str, dict[str, str]] = {}
    for entity in (raw_catalog or {}).get("entities") or []:
        metadata = entity.get("metadata") if isinstance(entity, dict) else None
        if not isinstance(metadata, dict) or not isinstance(metadata.get("name"), str):
            continue
        labels = metadata.get("labels") or {}
        keys = {str(entity.get("entityRef") or ""), metadata["name"]} - {""}
        state = str(labels.get(OPERATIONAL_STATE_LABEL) or "").strip().lower()
        if state in {"planned", "disabled"}:
            lifecycle.update(dict.fromkeys(keys, state))
        elif labels.get(OPERATIONAL_SCHEDULE_LABEL) == "night":
            ref = str(entity.get("entityRef") or "")
            row = {"id": metadata["name"], "entity_ref": ref, "name": str(metadata.get("title") or metadata["name"])}
            night.update(dict.fromkeys(keys, row if state in {"", "active"} else {}))
    off_window = not in_night_window(now or datetime.now(timezone.utc))
    result = []
    for row in rows:
        row_keys = (str(row.get("entity_ref") or ""), str(row.get("id") or ""))
        declared = next((lifecycle[key] for key in row_keys if key in lifecycle), None)
        answering = (row.get("effective_state") or row.get("state")) == "ok"
        if declared is not None and not answering:
            marked = {**row, "lifecycle": declared, "not_deployed": True}
            marked.update({key: "unknown" for key in ("state", "local_state", "effective_state") if key in row})
        elif any(key in night for key in row_keys):
            marked = {**row, "schedule": "night"}
            if off_window and not answering:
                marked.update({key: "scheduled" for key in ("state", "local_state", "effective_state") if key in row})
        else:
            marked = row
        result.append(marked)
    return [*result, *_unobserved_night_rows(rows, night)] if off_window else result


def _unobserved_night_rows(rows: list[dict[str, Any]], night: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
    """A stopped night App may leave no row at all: off-window it is scheduled, not unobserved."""
    known = {str(row.get(key) or "") for row in rows for key in ("entity_ref", "id")}
    missing = {row["id"]: row for row in night.values() if row and not known & {row["id"], row["entity_ref"]}}
    extra = {"url": None, "presentation_role": "support", "state": "scheduled", "schedule": "night"}
    return [{**row, **extra} for row in missing.values()]


_PROMETHEUS_KINDS = {
    # kind -> (label, PromQL template); names are validated by _SOURCE_RE ([A-Za-z0-9_.-]).
    "prometheus": ("job", 'min by (job) (up{{job=~"{selector}"}})'),
    "gatus": ("nabla_service_id", 'min by (nabla_service_id) (gatus_results_endpoint_success{{nabla_service_id=~"{selector}"}})'),
    "crowdsec-bouncer": ("bouncer", 'sum by (bouncer) (increase(cs_lapi_bouncer_requests_total{{bouncer=~"{selector}"}}[15m]))'),
}


async def prometheus_values(
    sources: dict[str, dict[str, str]],
    *,
    settings: HomelabPrometheusSettings | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, float]:
    """``"<kind>:<target>" -> value`` with one fixed query per kind; empty when Prometheus fails."""
    wanted: dict[str, set[str]] = {}
    for source in sources.values():
        if source["kind"] in _PROMETHEUS_KINDS:
            wanted.setdefault(source["kind"], set()).add(source["target"])
    effective = settings or HomelabPrometheusSettings()
    if not wanted or not effective.configured:
        return {}
    owns_client = client is None
    query_client = client or httpx.AsyncClient(
        base_url=effective.base_url,
        timeout=httpx.Timeout(effective.homelab_prometheus_timeout_seconds),
        headers=effective.access_headers,
        follow_redirects=False,
        trust_env=False,
    )
    values: dict[str, float] = {}
    try:
        for kind, targets in sorted(wanted.items()):
            label, template = _PROMETHEUS_KINDS[kind]
            # Only "." is special among [A-Za-z0-9_.-]; PromQL strings need the backslash doubled.
            selector = "|".join(sorted(target.replace(".", "\\\\.") for target in targets))
            for sample in await query_vector(query_client, template.format(selector=selector)):
                target = (sample.get("metric") or {}).get(label)
                value = sample_value(sample)
                if target in targets and value is not None:
                    values[f"{kind}:{target}"] = value
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("status-source prometheus query failed exception_type=%s", type(exc).__name__)
        return {}
    finally:
        if owns_client:
            await query_client.aclose()
    return values


def _source_state(
    source: dict[str, str],
    *,
    values: dict[str, float],
    runtime: TrueNASRuntimeSnapshot | None,
) -> tuple[str, str, str | None, bool] | None:
    """(state, evidence, observed_at, stale) or None when the source gave no answer."""
    kind, target = source["kind"], source["target"]
    if kind in _PROMETHEUS_KINDS:
        value = values.get(f"{kind}:{target}")
        if value is None:
            return None
        now = datetime.now(timezone.utc).isoformat()
        if kind == "prometheus":
            return ("ok" if value >= 1 else "fail"), f"prometheus up{{job={target}}}={value:g}", now, False
        if kind == "gatus":
            return ("ok" if value >= 1 else "fail"), f"gatus monitors of {target}={value:g}", now, False
        return ("ok" if value > 0 else "fail"), f"crowdsec LAPI pulls by {target} in 15m={value:.0f}", now, False
    if runtime is None or not runtime.reachable:
        return None
    if kind == "truenas-app":
        app = next((a for a in runtime.apps if target.casefold() in {a.app_id.casefold(), a.name.casefold()}), None)
        if app is None:
            return None
        state = app.state.strip().upper()
        local = "ok" if state == "RUNNING" else "fail" if state in {"STOPPED", "CRASHED"} else "warn"
        return local, f"truenas app {app.app_id}={state}", runtime.observed_at, runtime.stale
    running = sum(1 for app in runtime.apps if app.state.strip().upper() == "RUNNING")
    return ("ok" if running else "fail"), f"truenas apps running={running}", runtime.observed_at, runtime.stale


def apply_status_sources(
    rows: list[dict[str, Any]],
    sources: dict[str, dict[str, str]],
    *,
    values: dict[str, float],
    runtime: TrueNASRuntimeSnapshot | None,
) -> list[dict[str, Any]]:
    """Fill or add rows for catalog-declared sources, leaving probed rows untouched."""
    result = [dict(row) for row in rows]
    index: dict[str, int] = {}
    for position, row in enumerate(result):
        for key in (row.get("entity_ref"), row.get("id")):
            if key:
                index.setdefault(str(key), position)
    for name, source in sources.items():
        target = index.get(source["entity_ref"], index.get(name))
        current = result[target] if target is not None else None
        if current is not None and current.get("state") not in (None, "unknown"):
            continue
        if source["kind"] == "job":
            update: dict[str, Any] = {"state": "unknown", "not_deployed": True, "lifecycle": "job"}
        else:
            answer = _source_state(source, values=values, runtime=runtime)
            if answer is None:
                continue
            state, evidence, observed_at, stale = answer
            state = "unknown" if stale else state
            update = {
                "state": state,
                "reachable": state == "ok",
                "status_source": evidence,
                "observed_at": observed_at,
                "observation_stale": stale,
                **observation_clock(observed_at, stale=stale),
            }
        base = current or {"id": name, "name": source["name"], "url": None, "presentation_role": "support"}
        row = {**base, **update, "entity_ref": source["entity_ref"]}
        if target is None:
            index[name] = len(result)
            result.append(row)
        else:
            result[target] = row
    return result
