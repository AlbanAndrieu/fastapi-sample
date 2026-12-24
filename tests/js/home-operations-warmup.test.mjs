import assert from "node:assert/strict";
import { test } from "node:test";

const REVISION = "sha256:" + "a".repeat(64);

function publicServices(state) {
  return {
    schemaVersion: 2,
    model: "public-service-overview",
    catalogRevision: REVISION,
    catalogSource: "backstage-v2",
    boardState: state,
    services: [
      {
        name: "Gatus",
        kind: "Component",
        state: state === "fresh" ? "ok" : "unknown",
      },
      {
        name: "TrueNAS",
        kind: "Resource",
        state: state === "fresh" ? "fail" : "unknown",
      },
    ],
  };
}

function browserNode(id) {
  return {
    id,
    hidden: false,
    disabled: false,
    dataset: {},
    style: {},
    textContent: "",
    classList: { contains: () => false },
    children: [],
    attributes: {},
    replaceChildren(...children) {
      this.children = children;
    },
    append(...children) {
      this.children.push(...children);
    },
    setAttribute(name, value) {
      this.attributes[name] = value;
    },
    listeners: {},
    addEventListener(type, handler) {
      this.listeners[type] = handler;
    },
  };
}

test("cold Cloud page retries pending automatically without clicking Actualiser", async () => {
  const previous = Object.fromEntries(
    [
      "document",
      "window",
      "fetch",
      "setInterval",
      "setTimeout",
      "clearTimeout",
    ].map((name) => [name, globalThis[name]]),
  );
  const nodes = new Map();
  const timers = [];
  const calls = [];
  const session = new Map();
  const windowListeners = {};
  let reads = 0;
  let forcedState = null;
  const get = (id) => {
    if (!nodes.has(id)) nodes.set(id, browserNode(id));
    return nodes.get(id);
  };
  try {
    globalThis.document = {
      hidden: false,
      getElementById: get,
      createElement: () => browserNode("span"),
      createElementNS: (_namespace, tag) => browserNode(tag),
      addEventListener() {},
    };
    globalThis.window = {
      addEventListener: (type, handler) => {
        windowListeners[type] = handler;
      },
      sessionStorage: {
        getItem: (key) => session.get(key) || null,
        setItem: (key, value) => session.set(key, value),
        removeItem: (key) => session.delete(key),
      },
    };
    globalThis.setInterval = () => 1;
    globalThis.setTimeout = (fn, ms) => {
      const timer = { fn, ms, cleared: false };
      timers.push(timer);
      return timer;
    };
    globalThis.clearTimeout = (timer) => {
      timer.cleared = true;
    };
    globalThis.fetch = async (url) => {
      calls.push(url);
      if (url === "/api/ui/session") {
        return { ok: true, json: async () => ({ authenticated: false }) };
      }
      if (url !== "/api/ui/services") {
        throw Error("Unexpected private request " + url);
      }
      const data = publicServices(
        forcedState || (++reads === 1 ? "pending" : "fresh"),
      );
      return { ok: true, json: async () => data };
    };

    await import(
      new URL(
        "../../nabla/api/assets/home-operations.js?auto-warmup",
        import.meta.url,
      )
    );
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(get("home-services").textContent, "2");
    assert.equal(get("home-unknown").textContent, "2");
    assert.equal(get("home-ok").textContent, "0");
    assert.equal(get("home-scheduled").textContent, "0");
    assert.equal(get("home-fleet-meter").children.length, 1);
    assert.equal(
      get("home-fleet-meter").children[0].className,
      "op-meter-segment op-meter-segment-unknown",
    );
    assert.equal(
      get("home-fleet-meter").children[0].style.flexBasis,
      "100.0000%",
    );
    assert.equal(get("home-meter-unknown").textContent, "2 · 100.0 %");
    const retry = timers.find((timer) => !timer.cleared && timer.ms === 2000);
    assert.ok(
      retry,
      "Pending response must schedule another read in two seconds",
    );
    const cached = Array.from(session.values()).join("");
    assert.match(cached, /"unknown"/);
    assert.doesNotMatch(cached, /"ok"|"fail"|"warn"|token/i);

    retry.cleared = true;
    retry.fn();
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(get("home-ok").textContent, "1");
    assert.equal(get("home-fail").textContent, "1");
    assert.equal(get("home-unknown").textContent, "0");
    assert.equal(get("home-fleet-meter").children.length, 2);
    assert.equal(
      get("home-fleet-meter").children[0].style.flexBasis,
      "50.0000%",
    );
    assert.equal(
      get("home-fleet-meter").children[1].style.flexBasis,
      "50.0000%",
    );
    assert.equal(
      get("home-fleet-meter").attributes["aria-label"].includes(
        "instantané vérifié",
      ),
      true,
    );
    assert.equal(get("home-meter-fail").textContent, "1 · 50.0 %");

    // A later poll with new probe data must update in place: same segment
    // nodes (widths animate) and no "loading" flash of the status line.
    const segments = [...get("home-fleet-meter").children];
    const verifiedStatus = get("home-connection").textContent;
    get("home-refresh").listeners.click();
    assert.equal(get("home-connection").textContent, verifiedStatus);
    assert.equal(get("home-operations").attributes["aria-busy"], "true");
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(get("home-operations").attributes["aria-busy"], "false");
    assert.equal(get("home-fleet-meter").children[0], segments[0]);
    assert.equal(get("home-fleet-meter").children[1], segments[1]);
    calls.splice(4);

    // The poll lands while the server board revalidates: a young verified
    // paint stays on screen (no grey flash) and a quick re-read is scheduled.
    forcedState = "stale";
    get("home-refresh").listeners.click();
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(get("home-ok").textContent, "1");
    assert.equal(get("home-fleet-meter").dataset.historical, "false");
    assert.equal(get("home-connection").textContent, verifiedStatus);
    assert.ok(timers.some((timer) => !timer.cleared && timer.ms === 2000));
    calls.splice(4);
    assert.deepEqual(calls, [
      "/api/ui/services",
      "/api/ui/session",
      "/api/ui/services",
      "/api/ui/session",
    ]);

    // Network back: one read at once, without waiting for a tab switch.
    calls.length = 0;
    forcedState = "fresh";
    windowListeners.online();
    await new Promise((resolve) => setImmediate(resolve));
    assert.deepEqual(calls, ["/api/ui/services", "/api/ui/session"]);
    globalThis.document.hidden = true;
    windowListeners.online();
    assert.equal(calls.length, 2);
  } finally {
    for (const [name, value] of Object.entries(previous)) {
      if (value === undefined) delete globalThis[name];
      else globalThis[name] = value;
    }
  }
});

test("owner pulse renders while the board and telemetry are pending", async () => {
  const nodes = new Map();
  const get = (id) => {
    if (!nodes.has(id)) nodes.set(id, browserNode(id));
    return nodes.get(id);
  };
  const globals = {
    document: {
      hidden: false,
      getElementById: get,
      createElement: () => browserNode("span"),
      createElementNS: (_namespace, tag) => browserNode(tag),
      addEventListener() {},
    },
    window: {},
    setInterval: () => 1,
    setTimeout: () => 1,
    clearTimeout() {},
    fetch: async (url) => {
      if (url === "/api/health-board" || url === "/api/topology-telemetry") {
        await slowSources.promise;
        return response({});
      }
      if (url === "/api/ui/services") return response(publicServices("fresh"));
      if (url === "/api/ui/session") return response({ authenticated: true });
      if (url === "/api/home/appliance/pulse") {
        return response({ state: "not_configured" });
      }
      return response({});
    },
  };
  const previous = Object.fromEntries(
    Object.keys(globals).map((name) => [name, globalThis[name]]),
  );
  const slowSources = Promise.withResolvers();
  const response = (data) => ({ ok: true, json: async () => data });
  try {
    Object.assign(globalThis, globals);
    await import(
      new URL(
        "../../nabla/api/assets/home-operations.js?owner-incremental",
        import.meta.url,
      )
    );
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(get("home-operations").attributes["aria-busy"], "true");
    assert.match(get("home-pulse-source").textContent, /not_configured/);
  } finally {
    slowSources.resolve();
    await new Promise((resolve) => setImmediate(resolve));
    for (const [name, value] of Object.entries(previous)) {
      if (value === undefined) delete globalThis[name];
      else globalThis[name] = value;
    }
  }
});
