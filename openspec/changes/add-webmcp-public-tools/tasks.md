# Tâches — Outils WebMCP publics de l'UI FastAPI

## 1. Mise en œuvre et réception

- [x] 1.1 Inventaire anonyme du 22/12 (Cloud 1.89.2 et TrueNAS `:8091`) : seuls `/api/ui/services` et `/v2/version` répondent 200 ; `/api/site/health/v2`, `/api/site/catalog/v2` et `/api/public-topology` répondent 401 et sont exclus. Outils : `get_homelab_public_status` (`name`, `kind`, `state`, `serviceType`, plus `catalogRevision`/`boardState`) et `get_fastapi_sample_version` (`service`, `releaseVersion`, `buildRevision`).
- [x] 1.2 Coder le module `nabla/api/assets/` à chargement conditionnel (aucun effet sans API WebMCP), `fetch` same-origin `credentials: "omit"`, bornes d'entrée et de résultats, `unavailable` sur 401/403/404 ; ajuster la CSP seulement si nécessaire.
- [x] 1.3 Tests `tests/js/` : absence d'API → aucun enregistrement ; allowlist (champ sensible injecté absent du résultat) ; `credentials: "omit"` ; 404 → `unavailable`, jamais `down`.
- [x] 1.4 Valider L1/L2/L3 et OpenSpec strict au SHA de la PR. PR déjà fusionnée : reçu pris sur `master`, qui la contient. L3 `scripts/agent-publish.sh` réussi sur `master` `5d09c9b3` (1.95.0), 24/12/2026, Python 3.13 : gates, tests, mypy, pylint 9,76/10, import et `uv build` ; OpenSpec strict 22/22.
- [x] 1.5a Cloud 1.93.0 (`deployment_id` `a207f7c0-fcaa-4cbc-93d9-0eec75cd8cc1`), 24/12/2026 : `scripts/check-public-ui-browser.mjs`, Chromium 159, gestionnaire `toolManager` injecté selon l'IDL : 2 outils enregistrés, 138 services, champs limités à l'allowlist, lectures sans cookie malgré un cookie posé ; sans WebMCP, module non chargé. Chromium 159 n'expose pas `window.toolManager` (seulement l'ancien `document.modelContext`).
- [ ] 1.5b **RUNTIME_WAIT (LAN)** TrueNAS : `node scripts/check-public-ui-browser.mjs --base-url http://172.17.0.24:8091` → `verdict: PASS`. `toolManager` natif exige HTTPS (`SecureContext`) : l'injection le remplace.
- [ ] 1.5 Réception navigateur (origin trial Chrome/Edge) sur Cloud puis TrueNAS : outils listés, appel anonyme puis en session OWNER avec réponse identique ; DEPLOYED/ACCEPTED NOT_RUN jusqu'à cette preuve.

La roadmap conserve priorité, état et preuve ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
