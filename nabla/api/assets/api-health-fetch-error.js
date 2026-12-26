// Résumé du board quand /api/health-board ne fournit pas de /healthz exploitable.

// [classe du résumé, LED, texte] : seul un vrai échec est rouge.
const FETCH_ERROR_VIEWS = {
  restricted: [
    "neutral",
    "gray",
    "Detailed probes are unavailable; limited public inventory may still be accessible.",
  ],
  pending: [
    "neutral",
    "blue health-led--pending",
    "Health board is still being computed on this replica; it will refresh automatically.",
  ],
  failed: ["red", "red", "Could not load /healthz."],
};

export function showFetchError(message, resetRowsSignature) {
  const restricted =
    /Owner diagnostics (require sign-in|session unavailable)|Detailed diagnostics (access unavailable|are unavailable)/.test(
      message,
    );
  // Réplica neuf : premier calcul du board pas fini, ce n'est pas une panne.
  const pending = message.includes("Health board still computing");
  const listEl = document.getElementById("health-checks");
  // Stale-while-revalidate : un board en calcul garde les dernières lignes affichées.
  const keepRows =
    !restricted &&
    Boolean(
      document.querySelector(
        "#health-services-groups [data-service-key], #health-checks [data-service-key]",
      ),
    );
  if (!keepRows) {
    resetRowsSignature();
    listEl.innerHTML = "";
    const groupedEl = document.getElementById("health-services-groups");
    if (groupedEl) groupedEl.innerHTML = "";
  }
  const [summary, led, text] =
    FETCH_ERROR_VIEWS[
      restricted ? "restricted" : pending ? "pending" : "failed"
    ];
  document.getElementById("health-summary").className =
    `health-summary health-summary--${summary}`;
  document.getElementById("health-summary-led").className =
    `health-led health-led--${led}`;
  document.getElementById("health-summary-text").textContent = keepRows
    ? "Showing the last loaded evidence; current refresh is unavailable (historical)."
    : text;
  // Un visiteur anonyme ou un board en calcul n'est pas une panne applicative.
  const errEl = document.getElementById("health-fetch-error");
  errEl.hidden = restricted || pending;
  errEl.textContent = restricted || pending ? "" : message;
}
