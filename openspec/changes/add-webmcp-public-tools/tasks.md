# Tâches — Outils WebMCP publics de l'UI FastAPI

## 1. Mise en œuvre et réception

- [x] 1.1 Inventaire anonyme du 22/12 (Cloud 1.89.2 et TrueNAS `:8091`) : seuls `/api/ui/services` et `/v2/version` répondent 200 ; `/api/site/health/v2`, `/api/site/catalog/v2` et `/api/public-topology` répondent 401 et sont exclus. Outils : `get_homelab_public_status` (`name`, `kind`, `state`, `serviceType`, plus `catalogRevision`/`boardState`) et `get_fastapi_sample_version` (`service`, `releaseVersion`, `buildRevision`).
- [x] 1.2 Coder le module `nabla/api/assets/` à chargement conditionnel (aucun effet sans API WebMCP), `fetch` same-origin `credentials: "omit"`, bornes d'entrée et de résultats, `unavailable` sur 401/403/404 ; ajuster la CSP seulement si nécessaire.
- [x] 1.3 Tests `tests/js/` : absence d'API → aucun enregistrement ; allowlist (champ sensible injecté absent du résultat) ; `credentials: "omit"` ; 404 → `unavailable`, jamais `down`.
- [ ] 1.4 Valider L1/L2/L3 et OpenSpec strict au SHA de la PR.
- [ ] 1.5 Réception navigateur (origin trial Chrome/Edge) sur Cloud puis TrueNAS : outils listés, appel anonyme puis en session OWNER avec réponse identique ; DEPLOYED/ACCEPTED NOT_RUN jusqu'à cette preuve.

La roadmap conserve priorité, état et preuve ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
