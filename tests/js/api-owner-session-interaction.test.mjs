import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { runInNewContext } from "node:vm";

const ownerSource = readFileSync(
  fileURLToPath(
    new URL("../../nabla/api/assets/api-owner-session.js", import.meta.url),
  ),
  "utf8",
)
  .replace(
    /^import \{ withRequestDeadline \} from "\.\/api-request-deadline\.js";\s*/m,
    "",
  )
  .replace(/^export /gm, "");

async function flush() {
  for (let i = 0; i < 12; i += 1) await Promise.resolve();
}

// Execute the real OWNER controller with a simulated DOM. No browser,
// credentials, network or npm dependencies. Only synthetic keys are used.
function makeOwnerSession({
  postStatus = 200,
  postCode = null,
  authenticated = false,
  logoutBody = {},
  logoutStatus = 200,
  endSession = "",
  search = "",
} = {}) {
  const calls = [];
  const events = [];
  const elements = new Map();
  const element = (id) => {
    if (!elements.has(id)) {
      const listeners = new Map();
      elements.set(id, {
        hidden: true,
        textContent: "",
        value: "",
        dataset: {},
        focus() {
          events.push("input-focused");
        },
        addEventListener(name, callback) {
          listeners.set(name, [...(listeners.get(name) || []), callback]);
        },
        listeners,
        async fire(name, event = {}) {
          for (const handler of listeners.get(name) || []) await handler(event);
        },
      });
    }
    return elements.get(id);
  };
  element("owner-session-logout").dataset.endSession = endSession;
  const context = {
    CustomEvent,
    URLSearchParams,
    document: {
      hidden: false,
      getElementById: element,
      addEventListener() {},
      dispatchEvent(event) {
        events.push(event.type);
      },
    },
    window: {
      location: {
        search,
        reload() {
          events.push("reload");
        },
        assign(url) {
          events.push(`assign:${url}`);
        },
      },
      addEventListener() {},
    },
    fetch: async (path, options) => {
      calls.push({ path, method: options?.method || "GET" });
      if (path === "/api/ui/session/logout") {
        return {
          ok: logoutStatus === 200,
          status: logoutStatus,
          json: async () => logoutBody,
        };
      }
      if (path === "/api/ui/session" && options?.method === "POST") {
        return {
          ok: postStatus === 200,
          status: postStatus,
          json: async () => (postCode ? { code: postCode } : {}),
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({ authenticated, readOnlyDiagnostics: true }),
      };
    },
    withRequestDeadline: async (callback) => callback(undefined),
  };
  const compiled =
    "(() => { " +
    ownerSource +
    "\nreturn { installOwnerSessionControls, ownerSessionAvailable, reportOwnerSessionStatus }; })()";
  const api = runInNewContext(compiled, context, { timeout: 1000 });
  return { api, element, events, calls };
}

test("signed owner session needs no additional unlock", async () => {
  const f = makeOwnerSession({ authenticated: true });
  f.api.installOwnerSessionControls(() => f.events.push("authorized"));
  // The controller refreshes status asynchronously; wait for its signed
  // session read, then let its DOM update callback complete.
  assert.equal(await f.api.ownerSessionAvailable(), true);
  await new Promise((resolve) => setImmediate(resolve));
  await flush();

  assert.match(
    f.element("owner-session-state").textContent,
    /Owner session active/,
  );
  assert.doesNotMatch(
    f.element("owner-session-state").textContent,
    /Open detailed diagnostics/,
  );
  assert.equal(f.element("owner-session-login").hidden, true);
  assert.equal(f.element("owner-session-logout").hidden, false);
  assert.equal(
    f.element("owner-session-logout").textContent,
    "End owner session",
  );

  await f.element("owner-session-logout").fire("click");
  assert.ok(
    f.calls.some(
      (call) =>
        call.path === "/api/ui/session/logout" && call.method === "POST",
    ),
  );
  assert.ok(f.events.includes("reload"));
});

test("OWNER control installs one click handler and opens the form", async () => {
  const f = makeOwnerSession();
  f.api.installOwnerSessionControls(() => f.events.push("authorized"));
  f.api.installOwnerSessionControls(() => f.events.push("duplicate"));
  await flush();
  assert.equal(
    f.element("owner-session-login").listeners.get("click").length,
    1,
  );
  await f.element("owner-session-login").fire("click");
  assert.equal(f.element("owner-session-form").hidden, false);
  assert.ok(f.events.includes("input-focused"));
});

test("OWNER POST success clears the synthetic key and triggers callback once", async () => {
  const f = makeOwnerSession();
  f.api.installOwnerSessionControls(() => f.events.push("authorized"));
  await flush();
  await f.element("owner-session-login").fire("click");
  f.element("owner-session-key").value = "synthetic-fixture-not-a-real-key";
  await f.element("owner-session-form").fire("submit", { preventDefault() {} });
  assert.equal(f.element("owner-session-key").value, "");
  assert.equal(
    f.calls.filter((c) => c.path === "/api/ui/session" && c.method === "POST")
      .length,
    1,
  );
  assert.deepEqual(
    f.events.filter((event) => event === "authorized"),
    ["authorized"],
  );
});

for (const { status, code, expected } of [
  { status: 401, code: null, expected: "Incorrect diagnostics key" },
  {
    status: 403,
    code: "source_unverified",
    expected: "Home IP could not be verified",
  },
  {
    status: 403,
    code: "origin_unverified",
    expected: "same-origin verification failed",
  },
  { status: 503, code: "unconfigured", expected: "not configured" },
]) {
  test(
    "OWNER response " +
      status +
      "/" +
      (code || "default") +
      " does not authenticate",
    async () => {
      const f = makeOwnerSession({ postStatus: status, postCode: code });
      f.api.installOwnerSessionControls(() => f.events.push("authorized"));
      await flush();
      await f.element("owner-session-login").fire("click");
      f.element("owner-session-key").value = "synthetic-fixture-not-a-real-key";
      await f
        .element("owner-session-form")
        .fire("submit", { preventDefault() {} });
      assert.ok(!f.events.includes("authorized"));
      assert.equal(f.element("owner-session-key").value, "");
      assert.match(
        f.element("owner-session-state").textContent,
        new RegExp(expected, "i"),
      );
    },
  );
}

test("H16: logout accepts only the configured Keycloak end-session URL", async () => {
  const endSession =
    "https://keycloak.fixture.test/realms/nabla/protocol/openid-connect/logout?client_id=fastapi-sample";
  for (const [body, expected] of [
    [{ end_session: endSession }, `assign:${endSession}`],
    [{ end_session: "javascript:alert(1)" }, "reload"],
    [{ end_session: "https://unrelated.fixture.test/logout" }, "reload"],
  ]) {
    const f = makeOwnerSession({
      authenticated: true,
      logoutBody: body,
      endSession,
    });
    f.api.installOwnerSessionControls(() => {});
    await new Promise((resolve) => setImmediate(resolve));
    await flush();
    await f.element("owner-session-logout").fire("click");
    assert.ok(f.events.includes(expected), expected);
  }
});

test("H16: a refused sign-in offers another account", async () => {
  const f = makeOwnerSession({ search: "?operator=1&owner_login=retry" });
  f.api.installOwnerSessionControls(() => {});
  await new Promise((resolve) => setImmediate(resolve));
  await flush();
  assert.match(f.element("owner-session-state").textContent, /another account/);
  assert.equal(f.element("owner-session-keycloak-switch").hidden, false);
});

test("homepage profile consumes the existing session result without another GET", async () => {
  const f = makeOwnerSession();
  f.api.installOwnerSessionControls(() => {}, { externalStatus: true });
  await flush();
  assert.equal(f.calls.length, 0);
  f.api.reportOwnerSessionStatus({
    authenticated: false,
    readOnlyDiagnostics: true,
  });
  assert.equal(f.element("owner-profile-label").textContent, "Sign in");
  assert.equal(f.element("owner-session-diagnostics").hidden, true);
  f.api.reportOwnerSessionStatus({ authenticated: true });
  assert.equal(f.element("owner-profile-label").textContent, "Profile");
  assert.equal(f.element("owner-session-diagnostics").hidden, false);
  assert.equal(f.element("owner-session-keycloak").hidden, true);
  assert.equal(f.element("owner-session-keycloak-switch").hidden, false);
  f.api.reportOwnerSessionStatus(null);
  assert.equal(f.element("owner-profile-label").textContent, "Sign in");
  assert.equal(f.element("owner-session-diagnostics").hidden, true);
  assert.equal(f.calls.length, 0);
});

test("logout failure does not claim that the session ended", async () => {
  const f = makeOwnerSession({ authenticated: true, logoutStatus: 403 });
  f.api.installOwnerSessionControls(() => {});
  await flush();
  await f.element("owner-session-logout").fire("click");
  assert.match(
    f.element("owner-session-state").textContent,
    /not be confirmed/,
  );
  assert.equal(f.element("owner-profile-label").textContent, "Profile");
  assert.ok(!f.events.includes("reload"));
});

test("unavailable fallback cannot be exposed by anonymous read-only state", () => {
  const f = makeOwnerSession();
  f.element("owner-session-login").dataset.available = "false";
  f.element("owner-session-keycloak").dataset.available = "false";
  f.element("owner-session-keycloak-switch").dataset.available = "false";
  f.api.installOwnerSessionControls(() => {}, { externalStatus: true });
  f.api.reportOwnerSessionStatus({ readOnlyDiagnostics: true });
  assert.equal(f.element("owner-session-login").hidden, true);
  assert.equal(f.element("owner-session-keycloak").hidden, true);
  assert.equal(f.element("owner-session-keycloak-switch").hidden, true);
});
