#!/usr/bin/env python3
"""No-secret Chromium /api UI freeze diagnostic, with bounded async operations.

Browser evaluation is time-limited even when JS is consuming the main thread.
Results report *only* selected same-origin HTTP paths and counters.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

# The offline preflight must work even on a TrueNAS host without Playwright.
# Never install packages or download Chromium as part of diagnosis.
try:
    from playwright.async_api import Error as PlaywrightError
    from playwright.async_api import TimeoutError as PlaywrightTimeoutError
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None

    class PlaywrightError(Exception):
        """Placeholder only when the optional browser dependency is absent."""

    class PlaywrightTimeoutError(PlaywrightError):
        """Placeholder to preserve explicit failure handling in offline mode."""


TARGETS = {
    "cloud": "https://fastapi-sample.fastapicloud.dev/api",
    "staging": "https://fastapi-sample.albandrieu.com/api",
    "truenas": "http://172.17.0.24:8091/api",
}
ALLOWED = {
    "/api",
    "/api/ui/session",
    "/api/ui/services",
    "/api/health-board",
    "/api/site/health/v2",
    "/api/assets/api-health-entry.js",
    "/api/assets/api-health.js",
    "/api/assets/api-global-service-filter.js",
    "/api/assets/api-health-ui-final-followup.js",
    "/api/assets/api-probe-stable-order.js",
    "/api/assets/api-dom-render-signature.js",
}
MAX_RECORDS = 45
INIT_JS = r"""
(() => {
    window.__uiFreezeSample = { longTasks: 0, longTaskTotalMs: 0, frames: 0 };
    try {
        new PerformanceObserver((entries) => {
            for (const entry of entries.getEntries()) {
                window.__uiFreezeSample.longTasks += 1;
                window.__uiFreezeSample.longTaskTotalMs += entry.duration;
            }
        }).observe({ type: "longtask", buffered: true });
    } catch (_) {}
    const frame = () => {
        window.__uiFreezeSample.frames += 1;
        window.requestAnimationFrame(frame);
    };
    window.requestAnimationFrame(frame);
})();
"""
REPORT_JS = r"""
() => {
    const summary = document.getElementById("health-summary-text");
    return {
        summaryLoading: /loading/i.test(summary?.textContent || ""),
        publicRows: document.querySelectorAll("#public-services-list .public-service-card").length,
        detailedRows: document.querySelectorAll("#health-checks .health-row").length,
        ownerPanelVisible: (() => {
            const panel = document.getElementById("owner-session-panel");
            return Boolean(panel && !panel.hidden && getComputedStyle(panel).display !== "none");
        })(),
        ownerUnlockVisible: (() => {
            const panel = document.getElementById("owner-session-panel");
            const button = document.getElementById("owner-session-login");
            return Boolean(panel && button && !panel.hidden && !button.hidden &&
                getComputedStyle(panel).display !== "none" && getComputedStyle(button).display !== "none");
        })(),
        richAssetLoaded: performance.getEntriesByType("resource").some(entry =>
            /^\/api\/assets\/(r-[0-9a-f]+\/)?api-health\.js$/.test(new URL(entry.name).pathname)),
        statusFilterPresent: Boolean(document.getElementById("service-status-filter")),
        longTasks: window.__uiFreezeSample?.longTasks ?? null,
        longTaskTotalMs: Math.round(window.__uiFreezeSample?.longTaskTotalMs ?? 0),
        frames: window.__uiFreezeSample?.frames ?? null
    };
}
"""


def stable_path(url: str) -> str:
    """Path without the content hash that versions UI assets."""
    return re.sub(r"^/api/assets/r-[0-9a-f]+/", "/api/assets/", urlsplit(url).path)


def classify_chromium_start_failure(exc: BaseException) -> str:
    """Emit a fixed label, never Playwright stderr or executable paths."""
    message = str(exc).lower()
    if "executable doesn't exist" in message or "browser was not found" in message:
        return "chromium_binary_missing"
    if "host system is missing dependencies" in message or "error while loading shared libraries" in message:
        return "chromium_host_dependencies_missing"
    if "no usable sandbox" in message or "operation not permitted" in message or "permission denied" in message:
        return "chromium_sandbox_or_permissions"
    if "target page, context or browser has been closed" in message:
        return "chromium_process_closed"
    return "chromium_start_unknown"


async def check_browser_preflight() -> dict:
    """Check Playwright's pinned Chromium path without launching or networking."""
    if async_playwright is None:
        return {
            "state": "playwright_python_missing",
            "browser": "not_verified",
            "network_requests_sent": 0,
        }
    try:
        async with async_playwright() as playwright:
            chromium = Path(playwright.chromium.executable_path)
            available = chromium.is_file()
            executable = available and os.access(chromium, os.X_OK)
    except (PlaywrightError, OSError, asyncio.TimeoutError):
        return {"state": "playwright_driver_unavailable", "browser": "not_verified", "network_requests_sent": 0}
    except Exception as exc:
        # Playwright lève une Exception simple si son processus natif se ferme
        # avant l'initialisation (par exemple une bibliothèque système absente).
        if str(exc) != "Connection closed while reading from the driver":
            raise
        return {"state": "playwright_driver_unavailable", "browser": "not_verified", "network_requests_sent": 0}
    return {
        "state": "browser_binary_ready" if executable else "chromium_binary_missing",
        "browser": "present_executable" if executable else "missing_or_not_executable",
        "network_requests_sent": 0,
    }


def navigation_block(navigation_state: str, redirected: bool, status: int | None) -> tuple[str, str] | None:
    """Return (state, next_check) when the page must not be sampled."""
    # Never claim an empty/about:blank page was sampled after a
    # failed navigation. Access redirects are not JS freezes.
    if navigation_state != "committed":
        state = "navigation_timeout" if navigation_state == "timeout" else "navigation_failed"
        return state, "verify_pinned_http_transport"
    if redirected:
        return "redirected_off_origin", "verify_external_access_policy"
    if status in (401, 403):
        return "http_access_restricted", "verify_expected_authentication_policy"
    return None


async def observe_page(page, result: dict) -> None:
    await asyncio.sleep(8)
    try:
        sample = await asyncio.wait_for(page.evaluate(REPORT_JS), timeout=2)
        result.update(sample)
        if sample.get("summaryLoading") and not (sample.get("publicRows") or sample.get("detailedRows")):
            # A responsive JS thread can still display a
            # permanently loading UI. Never mark that healthy.
            result["state"] = "ui_loading_without_content"
            result["next_check"] = "inspect_ui_bootstrap_and_http_statuses"
        else:
            result["state"] = "sampled"
    except (asyncio.TimeoutError, PlaywrightTimeoutError):
        result["state"] = "main_thread_unresponsive"
    except PlaywrightError:
        result["state"] = "browser_page_unavailable"


async def check(target: str) -> dict:
    origin = urlsplit(TARGETS[target]).netloc
    safe_mode = os.getenv("API_UI_SAFE") == "1"
    full_mode = os.getenv("API_UI_FULL") == "1"
    operator_mode = os.getenv("API_UI_OPERATOR") == "1"
    page_url = TARGETS[target] + (
        "?ui_safe=1" if safe_mode else ("?ui_full=1&operator=1" if full_mode and operator_mode else "?ui_full=1" if full_mode else "?operator=1" if operator_mode else "")
    )
    http: list[dict] = []
    failures: list[dict] = []
    page_errors = [0]
    result: dict = {
        "target": target,
        "path": "/api",
        "state": "not_started",
        "safeMode": safe_mode,
        "fullMode": full_mode,
        "operatorMode": operator_mode,
    }
    if async_playwright is None:
        return {
            **result,
            "state": "playwright_python_missing",
            "next_check": "install_playwright_in_selected_python_environment",
            "http": [],
            "requestFailures": [],
            "pageErrors": 0,
        }
    phase = "launch_chromium"
    print(json.dumps({"phase": phase, "target": target}), flush=True)
    try:
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True, timeout=8000)
            try:
                phase = "create_browser_context"
                context = await browser.new_context(service_workers="block")
                page = await context.new_page()
                page.on(
                    "response",
                    lambda response: (
                        http.append({"path": stable_path(response.url), "status": response.status})
                        if urlsplit(response.url).netloc == origin and stable_path(response.url) in ALLOWED and len(http) < MAX_RECORDS
                        else None
                    ),
                )
                page.on(
                    "requestfailed",
                    lambda request: (
                        failures.append({"path": stable_path(request.url), "kind": "request_failed"})
                        if urlsplit(request.url).netloc == origin and stable_path(request.url) in ALLOWED and len(failures) < MAX_RECORDS
                        else None
                    ),
                )
                page.on("pageerror", lambda _error: page_errors.__setitem__(0, page_errors[0] + 1))
                await page.add_init_script(INIT_JS)

                status = None
                navigation_state = "not_started"
                phase = "navigate"
                print(json.dumps({"phase": phase, "target": target}), flush=True)
                try:
                    response = await page.goto(
                        page_url,
                        wait_until="commit",
                        timeout=10000,
                    )
                    status = response.status if response is not None else None
                    navigation_state = "committed"
                except PlaywrightTimeoutError:
                    navigation_state = "timeout"
                except PlaywrightError:
                    navigation_state = "failed"
                try:
                    redirected = urlsplit(page.url).netloc not in ("", origin)
                except (ValueError, TypeError):
                    redirected = False

                blocked = navigation_block(navigation_state, redirected, status)
                if blocked is not None:
                    result["state"], result["next_check"] = blocked
                else:
                    phase = "observe"
                    print(json.dumps({"phase": phase, "target": target}), flush=True)
                    await observe_page(page, result)
                result.update(
                    {
                        "navigationStatus": status,
                        "navigationState": navigation_state,
                        "redirectedOffOrigin": redirected,
                    },
                )
            finally:
                # Never hide the observed failure waiting for an unresponsive
                # page/browser to close; the JS launcher has a hard kill limit.
                try:
                    await asyncio.wait_for(browser.close(), timeout=2)
                except (asyncio.TimeoutError, PlaywrightError):
                    pass
    except (PlaywrightError, asyncio.TimeoutError) as exc:
        result["failedPhase"] = phase
        if phase == "launch_chromium":
            result["state"] = "browser_launch_unavailable"
            result["browserFailureClass"] = classify_chromium_start_failure(exc)
            result["next_check"] = "verify_local_chromium_binary_and_host_dependencies"
        elif phase == "create_browser_context":
            result["state"] = "browser_context_unavailable"
            result["next_check"] = "verify_browser_context_initialization"
        else:
            result["state"] = "browser_session_unavailable"
            result["next_check"] = "verify_browser_page_without_disclosing_runtime_errors"

    result.update(
        {
            "http": http[-MAX_RECORDS:],
            "requestFailures": failures[-MAX_RECORDS:],
            "pageErrors": page_errors[0],
        },
    )
    return result


def main() -> int:
    if os.getenv("API_UI_PREFLIGHT") == "1":
        report = asyncio.run(check_browser_preflight())
        print(json.dumps(report, sort_keys=True), flush=True)
        return 0 if report["state"] == "browser_binary_ready" else 2
    target = os.getenv("API_UI_TARGET", "cloud")
    if target not in TARGETS:
        print(json.dumps({"state": "invalid_target", "allowed": sorted(TARGETS)}))
        return 2
    result = asyncio.run(check(target))
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0 if result["state"] == "sampled" else 1


if __name__ == "__main__":
    raise SystemExit(main())
