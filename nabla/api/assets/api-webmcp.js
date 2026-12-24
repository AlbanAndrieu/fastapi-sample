// Outils WebMCP publics (brouillon W3C Web Machine Learning CG, origin trials
// Chrome/Edge), sur le modèle de nabla-site-alban#423 : un agent du navigateur
// ne reçoit que ce qu'un visiteur anonyme voit déjà. Lecture seule, routes
// same-origin anonymes, `credentials: "omit"` pour qu'une session OWNER
// n'élève jamais la réponse, et allowlist explicite de champs par résultat.

const MAX_RESULTS = 30;
const SERVICE_STATES = new Set(["ok", "warn", "fail", "unknown", "scheduled"]);

/** Lecture anonyme same-origin : null sur toute réponse non 2xx, jamais le corps d'erreur. */
export async function fetchPublicJson(path) {
  const response = await fetch(path, {
    credentials: "omit",
    cache: "no-store",
    headers: { Accept: "application/json" },
  });
  return response.ok ? response.json() : null;
}

const text = (value) =>
  typeof value === "string" ? value.trim().toLowerCase() : "";

const limit = (value, fallback = 10) =>
  Number.isInteger(value)
    ? Math.min(Math.max(value, 1), MAX_RESULTS)
    : fallback;

const str = (value) => (typeof value === "string" ? value : null);

const objectSchema = (properties = {}) => ({
  type: "object",
  properties,
  additionalProperties: false,
});

// Un refus ou une absence de source n'est jamais une panne.
const UNAVAILABLE = Object.freeze({ status: "unavailable" });

export function projectServices(
  payload,
  { query = "", state = "", max = 10 } = {},
) {
  if (!payload || !Array.isArray(payload.services)) return UNAVAILABLE;
  const services = payload.services
    .map((service) => ({
      name: str(service?.name),
      kind: str(service?.kind),
      state: SERVICE_STATES.has(service?.state) ? service.state : "unknown",
      serviceType: str(service?.serviceType),
    }))
    .filter((service) => service.name)
    .filter((service) => !state || service.state === state)
    .filter(
      (service) =>
        !query ||
        service.name.toLowerCase().includes(query) ||
        (service.serviceType ?? "").toLowerCase().includes(query),
    );
  return {
    status: "ok",
    catalogRevision: str(payload.catalogRevision),
    boardState: str(payload.boardState),
    total: services.length,
    services: services.slice(0, max),
  };
}

export function projectVersion(payload) {
  if (!payload || typeof payload !== "object") return UNAVAILABLE;
  return {
    status: "ok",
    service: str(payload.service),
    releaseVersion: str(payload.release_version),
    buildRevision: str(payload.build_revision),
  };
}

const result = { type: "object" };
// Lecture seule déclarée à l'agent ; les autres indications restent « unknown ».
const annotations = { effectHint: "none" };

// Erreur réseau ou JSON invalide : même réponse qu'un refus.
const readSafely = (fetchJson, path) => fetchJson(path).catch(() => null);

export function buildPublicTools(fetchJson = fetchPublicJson) {
  return [
    {
      name: "get_homelab_public_status",
      naturalLanguageProperties: {
        title: "Homelab public status",
        description:
          "Public health state (ok, warn, fail, unknown, scheduled) of the homelab services in the public directory. No operational detail.",
        inputSchema: objectSchema({
          query: { type: "string" },
          state: { type: "string", enum: [...SERVICE_STATES] },
          limit: { type: "integer", minimum: 1, maximum: MAX_RESULTS },
        }),
        outputSchema: result,
        annotations,
      },
      execute: async (input = {}) =>
        projectServices(await readSafely(fetchJson, "/api/ui/services"), {
          query: text(input.query),
          state: text(input.state),
          max: limit(input.limit),
        }),
    },
    {
      name: "get_fastapi_sample_version",
      naturalLanguageProperties: {
        title: "FastAPI Sample version",
        description:
          "Release version and build revision of this FastAPI Sample deployment.",
        inputSchema: objectSchema(),
        outputSchema: result,
        annotations,
      },
      execute: async () =>
        projectVersion(await readSafely(fetchJson, "/v2/version")),
    },
  ];
}

/** Enregistre les outils si le navigateur expose WebMCP ; sinon ne fait rien. */
export function installWebMcpTools(
  win = globalThis,
  fetchJson = fetchPublicJson,
) {
  const manager = win?.toolManager;
  if (typeof manager?.registerTool !== "function") return 0;
  const tools = buildPublicTools(fetchJson);
  for (const tool of tools) {
    Promise.resolve()
      .then(() => manager.registerTool(tool))
      .catch(() => undefined);
  }
  return tools.length;
}
