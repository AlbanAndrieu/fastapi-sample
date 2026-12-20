// Owner UI authentication: never persist the diagnostics key in browser storage.
import { withRequestDeadline } from "./api-request-deadline.js";

const SESSION_DEADLINE_MS = 4500;
let statusPromise = null;

export function resetOwnerSessionStatus() {
  statusPromise = null;
}

async function sessionCapabilities() {
  if (!statusPromise) {
    statusPromise = withRequestDeadline(async (signal) => {
      const response = await fetch("/api/ui/session", {
        signal,
        credentials: "same-origin",
        cache: "no-store",
        headers: { Accept: "application/json" },
      });
      if (!response.ok) return { authenticated: false, readOnly: false };
      const status = await response.json();
      return {
        authenticated: status.authenticated === true,
        readOnly: status.readOnlyDiagnostics === true,
        provider:
          status.provider === "cloudflare_access" ? "cloudflare_access" : "",
      };
    }, SESSION_DEADLINE_MS).catch(() => ({
      // Fail closed for diagnostic/owner capabilities; the public directory
      // is rendered separately without an owner session.
      authenticated: false,
      readOnly: false,
    }));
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

export function installOwnerSessionControls(onAuthenticated) {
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
  function update(authenticated, readable = false, provider = "") {
    activeProvider = authenticated ? provider : "";
    state.textContent = authenticated
      ? activeProvider === "cloudflare_access"
        ? "Owner authorized via Cloudflare Access."
        : "Owner session active (renewed while this page refreshes; 20 min idle closes it). Detailed diagnostics are available."
      : readable
        ? "Owner locked. Read-only diagnostics permitted; sign in for OWNER access (Keycloak reopens it without a password while its own session is valid)."
        : "Owner locked. Public service status remains available; Keycloak sign-in reopens OWNER access without a password while its own session is valid.";
    login.hidden = authenticated;
    // Lien PKCE Keycloak (facultatif dans le gabarit) : masqué une fois la session ouverte.
    const keycloak = document.getElementById("owner-session-keycloak");
    if (keycloak) keycloak.hidden = authenticated;
    // H16 : changer de compte (sélecteur Keycloak puis Microsoft) quand la session est fermée.
    const keycloakSwitch = document.getElementById(
      "owner-session-keycloak-switch",
    );
    if (keycloakSwitch) keycloakSwitch.hidden = authenticated;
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
          detail: { authenticated },
        }),
      );
    }
  }

  // Re-check a short-lived signed session when returning to the app.
  // Network transitions do not grant OWNER access; the server still checks
  // the source IP and the signed cookie. Never read or retain the key.
  let sessionCheck = 0;
  function refreshStatus() {
    // Do not erase a key currently being entered while changing networks.
    if (!form.hidden) return;
    const check = ++sessionCheck;
    resetOwnerSessionStatus();
    void Promise.all([
      ownerSessionAvailable(),
      diagnosticsReadAvailable(),
    ]).then(async ([authenticated, readable]) => {
      const { provider } = await sessionCapabilities();
      if (check === sessionCheck && form.hidden)
        update(authenticated, readable, provider);
    });
  }
  refreshStatus();
  window.addEventListener("online", refreshStatus);
  window.addEventListener("pageshow", refreshStatus);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refreshStatus();
  });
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
    sessionCheck += 1;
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
      resetOwnerSessionStatus();
      update(true);
      onAuthenticated();
    } catch (error) {
      update(false);
      state.textContent = String(error?.message || error);
    }
  });
  logout.addEventListener("click", async () => {
    const cloudflare = activeProvider === "cloudflare_access";
    let endSession = "";
    try {
      const response = await fetch("/api/ui/session/logout", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
      });
      const body = await response.json().catch(() => ({}));
      // Fin de session Keycloak (H16) : sinon la reconnexion reprend le même compte.
      if (
        typeof body?.end_session === "string" &&
        body.end_session.startsWith("https://")
      )
        endSession = body.end_session;
    } finally {
      resetOwnerSessionStatus();
      update(false);
      if (cloudflare) window.location.assign("/cdn-cgi/access/logout");
      else if (endSession) window.location.assign(endSession);
      else window.location.reload();
    }
  });
}
