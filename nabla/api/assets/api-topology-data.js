let topologyRequest = null;

async function fetchJson(url) {
  const response = await fetch(url, {
    cache: "no-store",
    headers: { Accept: "application/json", "Cache-Control": "no-cache" },
  });
  if (!response.ok) {
    const error = new Error(`HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return response.json();
}

async function loadTopology() {
  try {
    const topology = await fetchJson("/api/public-topology");
    return {
      ...topology,
      source: topology.source || topology.projection || "public-topology",
    };
  } catch (error) {
    return {
      nodes: [],
      relations: [],
      source: "public-topology-unavailable",
      error: error.message,
      status: error.status,
      endpoint: "/api/public-topology",
    };
  }
}

export function fetchTopology({ force = false } = {}) {
  if (force) topologyRequest = null;
  if (!topologyRequest) topologyRequest = loadTopology();
  return topologyRequest;
}

// La topologie est réservée au propriétaire depuis #356 : un refus 401/403
// renvoie vers la connexion de /api plutôt que vers un code HTTP brut.
export function topologyUnavailableMessage(topology) {
  if (topology.status === 401 || topology.status === 403) {
    return "Topology requires an owner session: sign in on /api (Keycloak or Cloudflare Access), then reload this page.";
  }
  const from = topology.endpoint ? ` from ${topology.endpoint}` : "";
  return `Topology unavailable${from}${topology.error ? `: ${topology.error}` : "."}`;
}
