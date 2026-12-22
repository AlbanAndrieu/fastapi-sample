# Tâches — Outils WebMCP publics de l'UI FastAPI

## 1. Mise en œuvre et réception

- [ ] 1.1 Inventorier les routes réellement publiques (anonymes sur Cloud et TrueNAS) parmi `/api/ui/services`, `/api/site/health/v2`, `/api/site/catalog/v2`, `/api/public-topology`, `/v2/version` ; fixer la liste des outils et l'allowlist de champs par outil, alignées sur les noms du Site (#423) quand la donnée est la même.
- [ ] 1.2 Coder le module `nabla/api/assets/` à chargement conditionnel (aucun effet sans API WebMCP), `fetch` same-origin `credentials: "omit"`, bornes d'entrée et de résultats, `unavailable` sur 401/403/404 ; ajuster la CSP seulement si nécessaire.
- [ ] 1.3 Tests `tests/js/` : absence d'API → aucun enregistrement ; allowlist (champ sensible injecté absent du résultat) ; `credentials: "omit"` ; 404 → `unavailable`, jamais `down`.
- [ ] 1.4 Valider L1/L2/L3 et OpenSpec strict au SHA de la PR.
- [ ] 1.5 Réception navigateur (origin trial Chrome/Edge) sur Cloud puis TrueNAS : outils listés, appel anonyme puis en session OWNER avec réponse identique ; DEPLOYED/ACCEPTED NOT_RUN jusqu'à cette preuve.

La roadmap conserve priorité, état et preuve ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
