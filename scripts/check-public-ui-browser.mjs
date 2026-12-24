#!/usr/bin/env node
// Recette navigateur en lecture, sans compte ni secret, d'un runtime déployé :
//   node scripts/check-public-ui-browser.mjs --base-url https://fastapi-sample.fastapicloud.dev
// --local-assets sert le JS/CSS du checkout à la place de celui du runtime :
// utile avant fusion, mais ce n'est alors pas une preuve de déploiement.
// Code retour : 0 PASS, 1 FAIL, 2 NOT_RUN (runtime injoignable).
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { basename } from "node:path";
import { parseArgs } from "node:util";

const { values } = parseArgs({
  options: {
    "base-url": { type: "string" },
    "local-assets": { type: "boolean", default: false },
  },
});
const base = new URL(values["base-url"] ?? "");
if (!/^https?:$/.test(base.protocol) || base.username || base.pathname !== "/")
  throw new Error(
    "--base-url attend une origine http(s) sans identifiant ni chemin",
  );

const { chromium, devices } = createRequire(import.meta.url)("playwright");
const ASSETS = new URL("../nabla/api/assets/", import.meta.url);
const ANONYMOUS_API = new Set(["/api/ui/services", "/api/ui/session"]);
// Au-delà de 90 s, /api ne peut plus présenter sa dernière lecture comme actuelle.
const OUTAGE_MS = 85_000;
// /api espace ses lectures de 5 s : la reprise peut être différée d'autant.
const RECOVERY_MS = 8_000;
const STATES = ["ok", "warn", "fail", "unknown", "scheduled"];
const results = [];

function check(name, pass, evidence) {
  results.push({ name, outcome: pass ? "PASS" : "FAIL", evidence });
}

async function open(browser, path, { device = {}, init } = {}) {
  const context = await browser.newContext(device);
  if (values["local-assets"])
    await context.route("**/api/assets/**", async (route) => {
      const file = new URL(
        basename(new URL(route.request().url()).pathname),
        ASSETS,
      );
      const body = await readFile(file).catch(() => null);
      if (!body) return route.continue();
      const type = file.pathname.endsWith(".css")
        ? "text/css"
        : "text/javascript";
      return route.fulfill({ body, contentType: type });
    });
  if (init) await context.addInitScript(init);
  const page = await context.newPage();
  const seen = { paths: [], errors: [] };
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.origin === base.origin) seen.paths.push(url.pathname);
  });
  page.on("pageerror", (error) => seen.errors.push(error.message));
  const ready = page.waitForResponse((r) =>
    r.url().endsWith("/api/ui/services"),
  );
  await Promise.all([ready, page.goto(new URL(path, base).href)]);
  await page.waitForFunction(() => {
    const summary = document.getElementById("public-services-summary");
    const total = document.getElementById("home-services");
    return (
      /\d+ services/.test(summary?.innerText ?? "") ||
      /^\d+$/.test(total?.innerText ?? "")
    );
  });
  return { context, page, seen };
}

/** Compteurs affichés, sur l'accueil comme sur /api. */
function counts(page) {
  return page.evaluate((states) => {
    const summary = document.getElementById(
      "public-services-summary",
    )?.innerText;
    const read = (state) =>
      Number(
        summary
          ? summary.match(new RegExp(`(\\d+) ${state.toUpperCase()}`))?.[1]
          : document.getElementById(`home-${state}`)?.textContent,
      );
    const total = Number(
      summary
        ? summary.match(/(\d+) services/)?.[1]
        : document.getElementById("home-services")?.textContent,
    );
    return {
      total,
      ...Object.fromEntries(states.map((state) => [state, read(state)])),
    };
  }, STATES);
}

const sum = (row) => STATES.reduce((total, state) => total + row[state], 0);

async function firstVisit(browser, path, label, device) {
  const { context, page, seen } = await open(browser, path, { device });
  await page.waitForTimeout(3000);
  const row = await counts(page);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - innerWidth,
  );
  const api = [
    ...new Set(
      seen.paths.filter(
        (p) => p.startsWith("/api/") && !p.startsWith("/api/assets/"),
      ),
    ),
  ];
  const name = `première visite ${path} ${label}`;
  check(
    `${name} : cinq états = total`,
    row.total > 0 && sum(row) === row.total,
    row,
  );
  check(
    `${name} : aucun appel OWNER`,
    api.every((p) => ANONYMOUS_API.has(p)),
    api,
  );
  check(
    `${name} : sans erreur ni débordement`,
    !seen.errors.length && overflow <= 0,
    { errors: seen.errors, overflow },
  );
  check(
    `${name} : WebMCP absent, module non chargé`,
    !seen.paths.some((p) => p.endsWith("/api-webmcp.js")),
    {},
  );
  await context.close();
}

async function networkLoss(browser, path) {
  const { context, page } = await open(browser, path);
  await page.waitForTimeout(3000);
  const online = await counts(page);
  await context.setOffline(true);
  await page.waitForTimeout(10_000);
  await page.evaluate(() =>
    document.dispatchEvent(new Event("visibilitychange")),
  );
  await page.waitForTimeout(OUTAGE_MS);
  const offline = await counts(page);
  const historical = await page.evaluate(
    () =>
      document.getElementById("public-services-summary")?.dataset
        .snapshotKind === "historical" ||
      /historical/.test(
        document.getElementById("home-fleet-source")?.textContent ?? "",
      ),
  );
  // Dernière lecture conservée si elle est annoncée historique, sinon inconnu.
  const kept = STATES.every((state) => offline[state] === online[state]);
  check(
    `perte réseau ${path} : tout inconnu ou dernier état daté, aucune panne ajoutée`,
    offline.total > 0 &&
      (offline.unknown === offline.total || (historical && kept)),
    { historical, ...offline },
  );
  const started = Date.now();
  const reread = page
    .waitForResponse((r) => r.url().endsWith("/api/ui/services") && r.ok(), {
      timeout: RECOVERY_MS,
    })
    .then(
      () => true,
      () => false,
    );
  await context.setOffline(false);
  const recovered = await reread;
  await page.waitForTimeout(500);
  const back = await counts(page);
  check(
    `reprise ${path} : relecture sans changer d'onglet`,
    recovered && sum(back) === back.total,
    {
      recovered,
      ms: Date.now() - started - 500,
      ...back,
    },
  );
  await context.close();
}

async function webMcp(browser) {
  // Gestionnaire réduit à la signature de l'IDL : ne remplace pas l'origin trial.
  const init = () => {
    if (window.toolManager) return;
    window.webMcpTools = [];
    const registerTool = async (tool) => void window.webMcpTools.push(tool);
    Object.defineProperty(window, "toolManager", { value: { registerTool } });
  };
  const { context, page } = await open(browser, "/api", { init });
  await page.waitForFunction(() => window.webMcpTools?.length === 2);
  // Cookie factice : un outil ne doit jamais transmettre une session.
  await context.addCookies([
    { name: "refusal-probe", value: "1", url: base.href },
  ]);
  const sent = [];
  page.on("request", (request) => sent.push(request));
  const output = await page.evaluate(async () => {
    const [status, version] = window.webMcpTools;
    return {
      names: window.webMcpTools.map((tool) => tool.name),
      status: await status.execute({ limit: 2 }, {}),
      version: await version.execute({}, {}),
    };
  });
  const reads = sent.filter((r) =>
    /\/(api\/ui\/services|v2\/version)$/.test(r.url()),
  );
  const cookies = (await Promise.all(reads.map((r) => r.allHeaders()))).filter(
    (h) => h.cookie,
  );
  const fields = [
    ...new Set(output.status.services?.flatMap(Object.keys)),
  ].sort();
  check(
    "WebMCP : deux outils publics",
    output.names.join() ===
      "get_homelab_public_status,get_fastapi_sample_version",
    output.names,
  );
  check(
    "WebMCP : lecture sans cookie",
    reads.length >= 2 && cookies.length === 0,
    { reads: reads.length },
  );
  check(
    "WebMCP : allowlist de champs",
    output.status.status === "ok" &&
      fields.join() === "kind,name,serviceType,state",
    { fields, total: output.status.total },
  );
  check(
    "WebMCP : version servie",
    output.version.status === "ok",
    output.version,
  );
  await context.close();
}

let release = null;
try {
  const response = await fetch(new URL("/v2/version", base), {
    signal: AbortSignal.timeout(15_000),
  });
  if (response.ok) release = await response.json();
} catch {
  // Runtime injoignable : reçu NOT_RUN ci-dessous.
}
if (release) {
  const browser = await chromium.launch();
  const scenario = (name, run) =>
    run.catch((error) =>
      check(name, false, { error: error.message.split("\n")[0] }),
    );
  await Promise.all([
    scenario("première visite /", firstVisit(browser, "/", "bureau", {})),
    scenario("première visite /api", firstVisit(browser, "/api", "bureau", {})),
    scenario(
      "première visite / mobile",
      firstVisit(browser, "/", "mobile", devices["Pixel 7"]),
    ),
    scenario(
      "première visite /api mobile",
      firstVisit(browser, "/api", "mobile", devices["Pixel 7"]),
    ),
    scenario("perte réseau /", networkLoss(browser, "/")),
    scenario("perte réseau /api", networkLoss(browser, "/api")),
    scenario("WebMCP", webMcp(browser)),
  ]);
  await browser.close();
}
const failed = results.some((row) => row.outcome === "FAIL");
const verdict = !release ? "NOT_RUN" : failed ? "FAIL" : "PASS";
console.log(
  JSON.stringify(
    {
      schema_version: 1,
      checked_at: new Date().toISOString(),
      base_url: base.origin,
      assets: values["local-assets"] ? "checkout" : "deployed",
      deployed: release && {
        release_version: release.release_version,
        build_revision: release.build_revision,
        deployment_id: release.deployment_id,
      },
      verdict,
      webmcp_origin_trial: "NOT_RUN",
      results,
    },
    null,
    2,
  ),
);
process.exitCode = { PASS: 0, FAIL: 1, NOT_RUN: 2 }[verdict];
