import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { runInNewContext } from "node:vm";

const content = readFileSync(
  fileURLToPath(
    new URL("../../nabla/api/assets/api-health.js", import.meta.url),
  ),
  "utf8",
);
const body = content.slice(
  content.indexOf("async function bootstrapHealthUi()"),
);
// Public-only bootstrap ends at the first OWNER session read, not at a
// harmless query parameter declaration that may be shared by both modes.
const ownerReadBoundary = body.indexOf("  const [authenticated, readable] =");
assert.ok(
  ownerReadBoundary > 0,
  "owner session read boundary must remain explicit",
);
const publicBranch = body.slice(0, ownerReadBoundary);
const visibility = readFileSync(
  fileURLToPath(
    new URL("../../nabla/api/assets/api-health-visibility.js", import.meta.url),
  ),
  "utf8",
);
const publicFirstDom = visibility.slice(
  visibility.indexOf("export function enterPublicFirstDirectory("),
  visibility.indexOf("export function applyAccessVisibility("),
);

test("public /api defaults to the bounded catalogue, before permission probes", () => {
  assert.match(
    publicBranch,
    /const publicFirst = params\.get\("ui_safe"\) === "1" \|\| !fullDashboardRequested/,
  );
  assert.ok(publicBranch.indexOf("installPublicServiceOverview") > 0);
  assert.ok(
    body.indexOf("ownerSessionAvailable()") > body.indexOf("if (publicFirst)"),
  );
  assert.ok(
    body.indexOf("installGlobalServiceFilter()") >
      body.indexOf("if (publicFirst)"),
  );
});

test("detailed diagnostics remain explicitly opt-in, not privileged", () => {
  assert.match(body, /params\.get\("ui_full"\) === "1"/);
  assert.match(body, /params\.get\("operator"\) === "1"/);
  assert.match(
    publicFirstDom,
    /fullLink\.textContent = "Open detailed diagnostics"/,
  );
  assert.match(
    body,
    /await Promise\.all\(\[\s*ownerSessionAvailable\(\),\s*diagnosticsReadAvailable\(\),/,
  );
  assert.ok(!publicBranch.includes("ownerAuthenticated: true"));
});

test("explicit emergency safe mode never exposes advanced diagnostics", () => {
  assert.match(publicBranch, /visibility\.enterPublicFirstDirectory\(params\)/);
  assert.match(publicFirstDom, /params\.get\("ui_safe"\) !== "1"/);
  assert.match(publicBranch, /ownerAuthenticated: false/);
  assert.match(publicFirstDom, /element\.hidden = true/);
  assert.match(publicFirstDom, /health-cache-reset, \.health-refresh/);
  assert.ok(!publicFirstDom.includes("ownerAuthenticated: true"));
});

test("normal public landing has no observer-based decorations", () => {
  assert.ok(!publicBranch.includes("new MutationObserver"));
  assert.ok(!publicBranch.includes("installHealthUiFinalFollowup()"));
  assert.ok(!publicBranch.includes("installHealthBoardController()"));
  assert.ok(!publicBranch.includes("installGlobalServiceFilter()"));
});

const entry = readFileSync(
  fileURLToPath(
    new URL("../../nabla/api/assets/api-health-entry.js", import.meta.url),
  ),
  "utf8",
);
const page = readFileSync(
  fileURLToPath(new URL("../../nabla/api/ui.py", import.meta.url)),
  "utf8",
);

test("HTML selects a lightweight module with no eager rich UI imports", () => {
  assert.ok(page.includes('src="{asset_url("api-health-entry.js")}"'));
  assert.ok(entry.includes('from "./api-public-services.js"'));
  assert.ok(entry.includes('import("./api-health.js")'));
  const topLevelImports = entry
    .split("\n")
    .filter((line) => line.startsWith("import ") && line.includes(" from "));
  assert.deepEqual(topLevelImports, [
    'import { installPublicServiceOverview } from "./api-public-services.js";',
  ]);
  assert.ok(!entry.includes('from "./api-health-controller.js"'));
  assert.ok(!entry.includes('from "./api-health-ui-final-followup.js"'));
});

test("emergency safe always wins over requested full and operator modes", () => {
  assert.ok(entry.includes('const safeMode = params.get("ui_safe") === "1"'));
  assert.ok(entry.includes('const richMode = params.get("ui_full") === "1"'));
  assert.ok(
    entry.includes('const operatorMode = params.get("operator") === "1"'),
  );
  assert.ok(entry.includes("if (operatorMode && !safeMode)"));
  assert.ok(entry.includes("if (safeMode || !richMode)"));
  assert.ok(entry.includes("allowAdvancedLink: !safeMode"));
  assert.ok(entry.includes('target.searchParams.delete("ui_safe")'));
});

test("public mode never imports owner session, probes or DOM observers", () => {
  const publicOnly = entry.slice(
    0,
    entry.indexOf('  void import("./api-health.js")'),
  );
  assert.ok(!publicOnly.includes("ownerSessionAvailable("));
  assert.ok(!publicOnly.includes("diagnosticsReadAvailable("));
  assert.ok(!publicOnly.includes("MutationObserver"));
  assert.ok(
    publicOnly.includes(
      "installPublicServiceOverview({ ownerAuthenticated: false })",
    ),
  );
  assert.ok(entry.includes('void import("./api-health.js").catch'));
});

const ownerSession = readFileSync(
  fileURLToPath(
    new URL("../../nabla/api/assets/api-owner-session.js", import.meta.url),
  ),
  "utf8",
);

test("operator-only view shows OWNER sign-in before advanced code is imported", () => {
  assert.ok(entry.includes("panel.hidden = false"));
  assert.ok(entry.includes('import("./api-owner-session.js")'));
  assert.ok(
    entry.includes('ownerSessionReady = import("./api-owner-session.js")'),
  );
  assert.ok(
    entry.includes(
      "installOwnerSessionControls(() => window.location.reload())",
    ),
  );
  assert.ok(entry.includes("return ownerSessionAvailable()"));
  assert.ok(entry.includes("void ownerSessionReady.then((authenticated) =>"));
  assert.ok(entry.includes("if (!authenticated) {"));
  assert.ok(entry.includes("startRichDashboard();"));
  assert.ok(entry.includes('const richMode = params.get("ui_full") === "1"'));
  assert.ok(!entry.includes('link.textContent = "Owner access"'));
  assert.ok(entry.includes('link.textContent = "Open detailed diagnostics"'));
  assert.ok(
    entry.includes(
      "installOwnerSessionControls(() => window.location.reload())",
    ),
  );
});

test("safe mode never mounts OWNER controls or rich UI", () => {
  assert.ok(entry.includes("if (operatorMode && !safeMode)"));
  assert.ok(entry.includes("if (safeMode || !richMode)"));
  assert.ok(entry.includes("allowAdvancedLink: !safeMode"));
});

test("OWNER controller does not install duplicate handlers", () => {
  assert.ok(
    ownerSession.includes(
      'if (form.dataset.ownerSessionInitialized === "1") return',
    ),
  );
  assert.ok(
    ownerSession.includes('form.dataset.ownerSessionInitialized = "1"'),
  );
  assert.ok(ownerSession.includes('credentials: "same-origin"'));
  assert.ok(ownerSession.includes('"X-Diagnostics-Key": key'));
  assert.ok(!entry.includes("ownerAuthenticated: true"));
});

test("OWNER access is discoverable without frontend bootstrapping", () => {
  const navigation = readFileSync(
    new URL("../../nabla/api/navigation.py", import.meta.url),
    "utf8",
  );
  assert.ok(page.includes('render_shared_navigation("api"'));
  assert.ok(navigation.includes('id="shared-profile"'));
  assert.ok(navigation.includes('href="/api/ui/session/keycloak/login"'));
  assert.ok(
    entry.includes('const operatorMode = params.get("operator") === "1"'),
  );
  assert.ok(entry.includes('const richMode = params.get("ui_full") === "1"'));
  assert.ok(entry.includes('import("./api-owner-session.js")'));
});

test("OWNER session is refreshed on return without storing a diagnostics key", () => {
  assert.ok(
    ownerSession.includes('window.addEventListener("online", refreshStatus)'),
  );
  assert.ok(ownerSession.includes('window.addEventListener("pageshow"'));
  assert.ok(
    ownerSession.includes('document.addEventListener("visibilitychange"'),
  );
  assert.ok(ownerSession.includes("if (!form.hidden) return"));
  assert.ok(ownerSession.includes("resetOwnerSessionStatus()"));
  assert.ok(!ownerSession.includes("localStorage.setItem("));
  assert.ok(!ownerSession.includes("sessionStorage.setItem("));
});

test("owner status explicitly distinguishes read-only and OWNER authorization", () => {
  assert.ok(
    ownerSession.includes("return status.authenticated || status.readOnly"),
  );
  assert.ok(ownerSession.includes("reportOwnerSessionStatus(status)"));
  assert.ok(
    ownerSession.includes("Owner locked. Read-only diagnostics permitted"),
  );
  assert.ok(
    ownerSession.includes(
      "Owner session active (renewed while this page refreshes; 20 min idle closes it)",
    ),
  );
  assert.ok(ownerSession.includes("if (form.hidden || authenticated)"));
});

test("full dashboard never races OWNER sign-in or silently bypasses read access", () => {
  assert.ok(
    entry.includes("enterPublicDirectory({ allowAdvancedLink: true })"),
  );
  assert.ok(entry.includes("ownerSessionReady.then((authenticated) =>"));
  assert.ok(entry.includes("if (!authenticated) {"));
  assert.ok(entry.includes('import("./api-owner-session.js")'));
  assert.ok(entry.includes("diagnosticsReadAvailable()"));
  assert.ok(entry.includes("if (readable) startRichDashboard()"));
  assert.ok(entry.includes("window.setTimeout(() => {"));
  assert.ok(!entry.includes("ownerAuthenticated: true"));
});

const publicServicesSource = readFileSync(
  fileURLToPath(
    new URL("../../nabla/api/assets/api-public-services.js", import.meta.url),
  ),
  "utf8",
);

test("a stale or empty rich board keeps the dated public fallback visible", () => {
  const controller = readFileSync(
    fileURLToPath(
      new URL(
        "../../nabla/api/assets/api-health-controller.js",
        import.meta.url,
      ),
    ),
    "utf8",
  );
  assert.ok(entry.includes("function shouldCollapsePublicFallback(detail)"));
  assert.ok(
    entry.includes(
      "if (detailedShown || !shouldCollapsePublicFallback(event.detail)) return;",
    ),
  );
  assert.ok(!entry.includes("}, { once: true });\n  // An import may resolve"));
  assert.ok(controller.includes('state: snapshot?.state || "unknown"'));
  assert.ok(
    controller.includes(
      "serviceEvidenceCount: Array.isArray(snapshot?.homelab?.services)",
    ),
  );
  assert.ok(controller.includes("service?.probe_stale !== true"));
  const checks = [
    [{ state: "pending", refreshing: false, serviceEvidenceCount: 10 }, false],
    [{ state: "stale", refreshing: false, serviceEvidenceCount: 10 }, false],
    [{ state: "fresh", refreshing: true, serviceEvidenceCount: 10 }, false],
    [{ state: "fresh", refreshing: false, serviceEvidenceCount: 0 }, false],
    [{ state: "fresh", refreshing: false, serviceEvidenceCount: 10 }, true],
  ];
  const helper = entry.slice(
    entry.indexOf("function shouldCollapsePublicFallback(detail)"),
    entry.indexOf("\nfunction startRichDashboard()"),
  );
  const predicate = runInNewContext(`${helper}\nshouldCollapsePublicFallback;`);
  for (const [detail, expected] of checks) {
    assert.equal(predicate(detail), expected);
  }
});

test("rich fallback never registers a second public directory controller", () => {
  assert.ok(
    publicServicesSource.includes(
      'panel.dataset.publicServicesInitialized === "1"',
    ),
  );
  assert.ok(
    publicServicesSource.includes(
      'panel.dataset.publicServicesInitialized = "1"',
    ),
  );
  assert.ok(
    entry.includes('document.addEventListener("health-board-refreshed"'),
  );
  assert.ok(entry.includes("fallback.open = false;"));
  assert.ok(!entry.includes("if (fallback) fallback.hidden = true"));
});

test("the directory collapses once and never overrides manual reopening", () => {
  const predicate = entry.slice(
    entry.indexOf("function shouldCollapsePublicFallback(detail)"),
    entry.indexOf("\nfunction startRichDashboard()"),
  );
  const listener = entry.slice(
    entry.indexOf("  let detailedShown = false;"),
    entry.indexOf("  // An import may resolve"),
  );
  const panel = { hidden: false, open: true, dataset: {} };
  let onRefresh = null;
  const document = {
    getElementById: () => panel,
    addEventListener: (_name, handler) => {
      onRefresh = handler;
    },
  };
  runInNewContext(`${predicate}\n${listener}`, { document });
  const seen = [];
  for (const detail of [
    { state: "pending", refreshing: false, serviceEvidenceCount: 0 },
    { state: "fresh", refreshing: false, serviceEvidenceCount: 10 },
    { state: "fresh", refreshing: true, serviceEvidenceCount: 10 },
    { state: "stale", refreshing: false, serviceEvidenceCount: 10 },
    { state: "fresh", refreshing: false, serviceEvidenceCount: 10 },
  ]) {
    onRefresh({ detail });
    seen.push(panel.open);
    if (seen.length === 2) panel.open = true;
  }
  // Collapse once; manual reopening persists through background refresh.
  assert.deepEqual(seen, [true, false, true, true, true]);
  assert.equal(panel.hidden, false);
  assert.equal(panel.dataset.richReady, "true");
});
