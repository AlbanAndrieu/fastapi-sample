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
  const core = asset("api-health-core.js");
  assert.match(board, /error\.code = "board_pending"/);
  assert.doesNotMatch(board, /health snapshot refresh timed out/);
  assert.match(
    core,
    /const pending = message\.includes\("Health board still computing"\)/,
  );
  // Un vrai échec (HTTP 5xx…) reste rouge.
  assert.match(core, /: "health-summary health-summary--red"/);
  assert.match(core, /: "Could not load \/healthz\."/);
});
