"""Status evidence declared by the catalog for entities without an HTTP probe.

nabla-compose annotates such entities with ``albandrieu.com/status-source``:

- ``prometheus:<job>``: ``up{job="<job>"}`` (every target up = ok, any down = fail);
- ``truenas-app:<app>``: TrueNAS App state from the runtime snapshot;
- ``truenas:docker``: the TrueNAS App runtime (Docker) runs at least one App;
- ``job``: scheduled or on-demand job, idle between runs, never counted as unconfirmed.

Only rows still ``unknown`` are filled: a real probe always wins.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from nabla.api.homelab_runtime_models import TrueNASRuntimeSnapshot
from nabla.api.homelab_service_health import observation_clock
from nabla.api.prometheus_query import query_vector, sample_value
from nabla.settings.observability import HomelabPrometheusSettings

logger = logging.getLogger(__name__)

STATUS_SOURCE_ANNOTATION = "albandrieu.com/status-source"
_SOURCE_RE = re.compile(r"^(?:(prometheus|truenas-app):([A-Za-z0-9_.-]{1,80})|truenas:docker|job)$")


def status_sources(raw_catalog: dict[str, Any] | None) -> dict[str, dict[str, str]]:
    """Map entity name -> declared status source; malformed values are ignored."""
    result: dict[str, dict[str, str]] = {}
    for entity in (raw_catalog or {}).get("entities") or []:
        metadata = entity.get("metadata") if isinstance(entity, dict) else None
        if not isinstance(metadata, dict) or not isinstance(metadata.get("name"), str):
            continue
        value = str((metadata.get("annotations") or {}).get(STATUS_SOURCE_ANNOTATION) or "").strip()
        match = _SOURCE_RE.fullmatch(value)
        if not match:
            continue
        kind, target = (match.group(1), match.group(2)) if match.group(1) else (value, "")
        result[metadata["name"]] = {
            "kind": kind,
            "target": target,
            "entity_ref": str(entity.get("entityRef") or ""),
            "name": str(metadata.get("title") or metadata["name"]),
        }
    return result


async def prometheus_up_by_job(
    jobs: set[str],
    *,
    settings: HomelabPrometheusSettings | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, float]:
    """Lowest ``up`` value per job in one query; empty when Prometheus is absent or failing."""
    effective = settings or HomelabPrometheusSettings()
    if not jobs or not effective.configured:
        return {}
    owns_client = client is None
    query_client = client or httpx.AsyncClient(
        base_url=effective.base_url,
        timeout=httpx.Timeout(effective.homelab_prometheus_timeout_seconds),
        headers=effective.access_headers,
        follow_redirects=False,
        trust_env=False,
    )
    # Job names are validated by _SOURCE_RE ([A-Za-z0-9_.-]); escape the regex dot.
    selector = "|".join(sorted(re.escape(job) for job in jobs))
    try:
        samples = await query_vector(query_client, f'min by (job) (up{{job=~"{selector}"}})')
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("status-source prometheus query failed exception_type=%s", type(exc).__name__)
        return {}
    finally:
        if owns_client:
            await query_client.aclose()
    values: dict[str, float] = {}
    for sample in samples:
        job = (sample.get("metric") or {}).get("job")
        value = sample_value(sample)
        if job in jobs and value is not None:
            values[job] = value
    return values


def _source_state(
    source: dict[str, str],
    *,
    up: dict[str, float],
    runtime: TrueNASRuntimeSnapshot | None,
) -> tuple[str, str, str | None, bool] | None:
    """(state, evidence, observed_at, stale) or None when the source gave no answer."""
    kind, target = source["kind"], source["target"]
    if kind == "prometheus":
        if target not in up:
            return None
        now = datetime.now(timezone.utc).isoformat()
        return ("ok" if up[target] >= 1 else "fail"), f"prometheus up{{job={target}}}={up[target]:g}", now, False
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
    up: dict[str, float],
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
        position = index.get(source["entity_ref"], index.get(name))
        current = result[position] if position is not None else None
        if current is not None and current.get("state") not in (None, "unknown"):
            continue
        if source["kind"] == "job":
            update: dict[str, Any] = {"state": "unknown", "not_deployed": True, "lifecycle": "job"}
        else:
            answer = _source_state(source, up=up, runtime=runtime)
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
        if position is None:
            index[name] = len(result)
            result.append(row)
        else:
            result[position] = row
    return result
