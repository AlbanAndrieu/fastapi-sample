// Owner UI authentication: never persist the diagnostics key in browser storage.
import { withRequestDeadline } from "./api-request-deadline.js";

const SESSION_DEADLINE_MS = 4500;
let statusPromise = null;
let statusPending = false;
let lastStatus = null;
const statusListeners = new Set();

function normalizeStatus(status) {
  return {
    authenticated: status?.authenticated === true,
    readOnly: status?.readOnlyDiagnostics === true || status?.readOnly === true,
    provider:
      status?.provider === "cloudflare_access" ? "cloudflare_access" : "",
  };
}

// The homepage already reads /api/ui/session with its public snapshot.
// Accept that existing result instead of starting another request or timer.
export function reportOwnerSessionStatus(status, reason = "status") {
  lastStatus = normalizeStatus(status);
  for (const listener of statusListeners) listener(lastStatus, reason);
  return lastStatus;
}

export function resetOwnerSessionStatus() {
  statusPromise = null;
  statusPending = false;
}

async function sessionCapabilities() {
  if (!statusPromise) {
    const request = withRequestDeadline(async (signal) => {
      const response = await fetch("/api/ui/session", {
        signal,
        credentials: "same-origin",
        cache: "no-store",
        headers: { Accept: "application/json" },
      });
      if (!response.ok) return normalizeStatus(null);
      return normalizeStatus(await response.json());
    }, SESSION_DEADLINE_MS).catch(() => normalizeStatus(null));
    statusPromise = request;
    statusPending = true;
    // A response that predates login/logout must never resurrect the profile.
    void request.then((status) => {
      if (statusPromise === request) {
        statusPending = false;
        reportOwnerSessionStatus(status);
      }
    });
  }
  return statusPromise;
}

// Authentication and the temporary public read capability are distinct.
// Mutation controls MUST depend on ownerSessionAvailable alone.
export async function ownerSessionAvailable() {
  return (await sessionCapabilities()).authenticated;
}

export async function diagnosticsReadAvailable() {
  const status = await sessionCapabilities();
  return status.authenticated || status.readOnly;
}

export function installOwnerSessionControls(
  onAuthenticated,
  { externalStatus = false } = {},
) {
  const state = document.getElementById("owner-session-state");
  const login = document.getElementById("owner-session-login");
  const logout = document.getElementById("owner-session-logout");
  const form = document.getElementById("owner-session-form");
  const input = document.getElementById("owner-session-key");
  const cancel = document.getElementById("owner-session-cancel");
  if (!state || !login || !logout || !form || !input || !cancel) return;
  // Entry and rich dashboard may both request installation. Bind once only.
  if (form.dataset.ownerSessionInitialized === "1") return;
  form.dataset.ownerSessionInitialized = "1";

  let previousAuthentication = null;
  let activeProvider = "";
  function update(
    authenticated,
    readable = false,
    provider = "",
    reason = "status",
  ) {
    activeProvider = authenticated ? provider : "";
    state.textContent = authenticated
      ? activeProvider === "cloudflare_access"
        ? "Owner authorized via Cloudflare Access."
        : "Owner session active (renewed while this page refreshes; 20 min idle closes it). Detailed diagnostics are available."
      : readable
        ? "Owner locked. Read-only diagnostics permitted; sign in for OWNER access (Keycloak reopens it without a password while its own session is valid)."
        : "Owner locked. Public service status remains available; Keycloak sign-in reopens OWNER access without a password while its own session is valid.";
    const profile = document.getElementById("owner-profile-label");
    if (profile) {
      profile.dataset.authenticated = String(authenticated);
      profile.textContent = authenticated
        ? profile.dataset.profileLabel || "Profile"
        : profile.dataset.loginLabel || "Sign in";
    }
    const diagnostics = document.getElementById("owner-session-diagnostics");
    if (diagnostics) diagnostics.hidden = !authenticated;
    login.hidden = authenticated || login.dataset.available === "false";
    // Lien PKCE Keycloak (facultatif dans le gabarit) : masqué une fois la session ouverte.
    const keycloak = document.getElementById("owner-session-keycloak");
    if (keycloak) {
      keycloak.hidden = authenticated || keycloak.dataset.available === "false";
      if (!authenticated && keycloak.dataset.available === "false")
        state.textContent = "Keycloak sign-in unavailable from this access.";
    }
    // H16: switch account via the existing Keycloak prompt, even while signed in.
    const keycloakSwitch = document.getElementById(
      "owner-session-keycloak-switch",
    );
    if (keycloakSwitch)
      keycloakSwitch.hidden =
        keycloakSwitch.dataset.available === "false" ||
        activeProvider === "cloudflare_access";
    if (
      !authenticated &&
      new URLSearchParams(window.location.search).get("owner_login") === "retry"
    )
      state.textContent =
        "Sign-in was refused or cancelled. Use another account or provider and try again.";
    logout.hidden = !authenticated;
    logout.textContent =
      activeProvider === "cloudflare_access"
        ? "Sign out of Cloudflare Access"
        : "End owner session";
    form.hidden = true;
    input.value = "";
    if (previousAuthentication !== authenticated) {
      previousAuthentication = authenticated;
      document.dispatchEvent(
        new CustomEvent("owner-session-changed", {
          detail: { authenticated, reason },
        }),
      );
    }
  }

  // Every existing session read (including the rich automatic refresh)
  // updates the shared header. No additional polling is introduced.
  let sessionCheck = 0;
  statusListeners.add(({ authenticated, readOnly, provider }, reason) => {
    if (form.hidden || authenticated)
      update(authenticated, readOnly, provider, reason);
  });
  function refreshStatus() {
    // Do not erase a key currently being entered while changing networks.
    if (!form.hidden) return;
    if (statusPending) return;
    resetOwnerSessionStatus();
    void sessionCapabilities();
  }
  if (lastStatus)
    update(lastStatus.authenticated, lastStatus.readOnly, lastStatus.provider);
  if (!externalStatus) {
    // Reuse a pending read started by the rich entry instead of making another.
    void sessionCapabilities();
    window.addEventListener("online", refreshStatus);
    window.addEventListener("pageshow", (event) => {
      if (event.persisted) refreshStatus();
    });
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) refreshStatus();
    });
  }
  login.addEventListener("click", () => {
    form.hidden = false;
    input.focus();
  });
  cancel.addEventListener("click", () => {
    input.value = "";
    form.hidden = true;
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const key = input.value.trim();
    input.value = "";
    if (!key) return;
    // Ignore earlier unauthenticated status requests during this login.
    const check = ++sessionCheck;
    resetOwnerSessionStatus();
    try {
      const response = await fetch("/api/ui/session", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: { "X-Diagnostics-Key": key, Accept: "application/json" },
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        const reason = payload?.code;
        if (response.status === 401) {
          throw new Error("Incorrect diagnostics key (HTTP 401).");
        }
        if (response.status === 503 || reason === "unconfigured") {
          throw new Error(
            "Owner access is not configured on this FastAPI runtime (HTTP 503).",
          );
        }
        if (
          reason === "origin_unverified" ||
          payload?.detail === "Same-origin request required"
        ) {
          throw new Error(
            "Browser same-origin verification failed (HTTP 403).",
          );
        }
        if (response.status === 403 && reason === "source_unverified") {
          throw new Error(
            "Home IP could not be verified by FastAPI Cloud (HTTP 403). " +
              "Check the trusted source and proxy settings; your key was not checked.",
          );
        }
        if (response.status === 403) {
          throw new Error(
            "Owner access denied (HTTP 403). Check the response code " +
              "in Network; your diagnostics key may not have been checked.",
          );
        }
        throw new Error(
          `Diagnostics login unavailable (HTTP ${response.status}).`,
        );
      }
      if (check !== sessionCheck) return;
      resetOwnerSessionStatus();
      form.hidden = true;
      reportOwnerSessionStatus({ authenticated: true });
      onAuthenticated();
    } catch (error) {
      if (check !== sessionCheck) return;
      update(false);
      state.textContent = String(error?.message || error);
    }
  });
  logout.addEventListener("click", async () => {
    const cloudflare = activeProvider === "cloudflare_access";
    sessionCheck += 1;
    resetOwnerSessionStatus();
    logout.disabled = true;
    try {
      const response = await fetch("/api/ui/session/logout", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!response.ok) throw new Error("logout not confirmed");
      const body = await response.json().catch(() => ({}));
      // Only the exact server-rendered, configured Keycloak end-session URL
      // is accepted. A different HTTPS URL is not sufficient.
      let endSession = "";
      if (
        typeof body?.end_session === "string" &&
        body.end_session === logout.dataset.endSession &&
        body.end_session.startsWith("https://")
      )
        endSession = body.end_session;
      resetOwnerSessionStatus();
      reportOwnerSessionStatus(null, "logout");
      if (cloudflare) window.location.assign("/cdn-cgi/access/logout");
      else if (endSession) window.location.assign(endSession);
      else window.location.reload();
    } catch {
      state.textContent = "Sign-out could not be confirmed. Retry or reload.";
      logout.disabled = false;
    }
  });
}
