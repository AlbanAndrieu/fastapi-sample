import { installOwnerSessionControls } from "./api-owner-session.js";

const header = document.getElementById("shared-navigation");
if (header) {
  const disclosures = [
    document.getElementById("shared-menu"),
    document.getElementById("shared-profile"),
  ].filter(Boolean);

  function close(disclosure, restoreFocus = false) {
    if (!disclosure.open) return;
    disclosure.open = false;
    if (restoreFocus) disclosure.querySelector("summary")?.focus();
  }

  for (const disclosure of disclosures) {
    const summary = disclosure.querySelector("summary");
    summary?.setAttribute("aria-expanded", String(disclosure.open));
    disclosure.addEventListener("toggle", () => {
      summary?.setAttribute("aria-expanded", String(disclosure.open));
      if (disclosure.open) {
        for (const other of disclosures) if (other !== disclosure) close(other);
      } else if (disclosure.id === "shared-profile") {
        // Closing the profile must not retain an entered diagnostics key.
        const input = document.getElementById("owner-session-key");
        const form = document.getElementById("owner-session-form");
        if (input) input.value = "";
        if (form) form.hidden = true;
      }
    });
    disclosure.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !disclosure.open) return;
      event.preventDefault();
      close(disclosure, true);
    });
    disclosure.addEventListener("click", (event) => {
      if (event.target.closest("a[href]")) close(disclosure);
    });
  }
  document.addEventListener("pointerdown", (event) => {
    for (const disclosure of disclosures)
      if (!disclosure.contains(event.target)) close(disclosure);
  });

  // Preserve emergency safe mode's zero OWNER reads. Native details and
  // server-rendered sign-in links still work when JavaScript is unavailable.
  const safe =
    new URLSearchParams(window.location.search).get("ui_safe") === "1";
  if (!safe) {
    const home = header.dataset.page === "home";
    let wasAuthenticated =
      document.getElementById("owner-profile-label")?.dataset.authenticated ===
      "true";
    document.addEventListener("owner-session-changed", (event) => {
      const authenticated = event.detail?.authenticated === true;
      if (wasAuthenticated && !authenticated && !home) {
        // Drop the privileged view immediately before a clean reload or
        // the existing OIDC/Access logout navigation. Public data stays visible.
        for (const id of [
          "health-board-private-meta",
          "owner-readonly-detail",
          "truenas-platform",
          "runtime-topology",
          "topology-graph",
          "topology-details-list",
        ]) {
          const element = document.getElementById(id);
          if (element) element.hidden = true;
        }
        const directory = document.getElementById("public-services-panel");
        if (directory) directory.open = true;
        if (event.detail?.reason !== "logout") window.location.reload();
      }
      wasAuthenticated = authenticated;
    });
    installOwnerSessionControls(() => window.location.reload(), {
      externalStatus: home,
    });
  }
}
