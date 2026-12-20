import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const asset = (name) =>
  readFileSync(
    new URL(`../../nabla/api/assets/${name}`, import.meta.url),
    "utf8",
  );

test("the legend lists every LED color the rows can show", () => {
  const legend = asset("api-health-ui-polish.js");
  const css = asset("api-health-ui-polish.css");
  for (const color of [
    "green",
    "amber",
    "red",
    "gray",
    "blue",
    "purple",
    "teal",
    "pink",
  ]) {
    assert.match(legend, new RegExp(`"health-legend--${color}"`));
    assert.match(css, new RegExp(`\\.health-legend--${color} i \\{`));
  }
});

test("a board still computing is neutral, never 'Could not load /healthz'", () => {
  const board = asset("api-health-board.js");
  const view = asset("api-health-fetch-error.js");
  const controller = asset("api-health-controller.js");
  assert.match(board, /error\.code = "board_pending"/);
  assert.doesNotMatch(board, /health snapshot refresh timed out/);
  assert.match(
    view,
    /const pending = message\.includes\("Health board still computing"\)/,
  );
  // Un vrai échec (HTTP 5xx…) reste rouge ; un board en calcul garde ses lignes.
  assert.match(view, /failed: \["red", "red", "Could not load \/healthz\."\]/);
  assert.match(
    view,
    /const keepRows = pending && listEl\.childElementCount > 0/,
  );
  // Relire à la cadence « refreshing », pas après le délai d'erreur de 180 s.
  assert.match(
    controller,
    /error\?\.code === "board_pending"\s*\?\s*\{ state: "pending", refreshing: true \}/,
  );
  assert.match(
    controller,
    /scheduleAutomaticRefresh\(nextRefreshDelay\(await initialLoad\)\)/,
  );
});

test("an expanded sticky filter never traps the page scroll", () => {
  const css = asset("api-service-diagnostics.css");
  const rule = css.match(
    /\.service-filter--global\[data-stuck="true"\]\[data-expanded="true"\] \{[^}]*\}/,
  )?.[0];
  assert.ok(rule);
  assert.match(rule, /max-height: 60dvh;/);
  assert.match(rule, /overscroll-behavior: auto;/);
  assert.doesNotMatch(rule, /contain/);
});
