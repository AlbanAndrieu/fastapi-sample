# Tâches — Réception inter-dépôts Backstage V2 — H17/F11

## 1. Résidus à réceptionner

- [ ] 1.1 Collecter quatre reçus datés du même déploiement, digests réels, entityRef, catalogRevision et identité hôte.
  - [x] 1.1a Identité Cloud prouvée sans `build_revision` (nul sur Cloud) : `deployment_id` de `/v2/version` = `external_id` du contrôle GitHub « FastAPI Cloud - fastapi-sample », donc un commit exact. Le 23/12/2026 : `a207f7c0-fcaa-4cbc-93d9-0eec75cd8cc1` = `27139a65` (release 1.93.0). Commande : `gh api repos/AlbanAndrieu/fastapi-sample/commits/<sha>/check-runs --jq '.check_runs[]|select(.app.slug=="fastapi-cloud")|.external_id'`. Reste TrueNAS (digest) et le Site.
- [ ] 1.2 Comparer /api/homelab/versions en OWNER à l'image déployée et inventorier les entrées sans digest/LTS côté Compose.
- [ ] 1.3 Vérifier ACL négatives, divergences de révision, lecteurs V1 inter-dépôts et rollback documenté.
- [x] 1.4 [OWNER] Obtenir la réception OWNER datée avant toute suppression V1 (catalogue V2 accepté par le propriétaire le 23/12/2026 ; 1.1 à 1.3 restent à recevoir).

## 2. Validation et clôture

- [x] 2.1 Valider ce changement avec `openspec validate receive-catalog-v2-h17 --strict` (CLI épinglé dans `openspec/tooling`). Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.

## 3. Capacités de supervision

- [x] 3.1 (25/12) Consommer les capacités de supervision déclarées dans les
  entités V2 vérifiées, sans mapping de jobs dans l'UI. Distinguer absent,
  non configuré et scrape observé. Conserver exclusivement les deux caches V2
  octet pour octet (démarrage à froid et fallback) ; aucun lecteur V1.
- [ ] 3.2 NOT_RUN : réception de la révision Compose et observations réelles
  Keycloak (TCP, ready, scrape) depuis OWNER ; aucune sonde supplémentaire.

- [ ] 3.3 Réception holistique opérateur : dimensions et emplacements stables sur mobile/desktop,
  historique grisé avec son âge, aucune réouverture de drill-down, comparaison des
  11 slots, couverture fan-out et liste des slots non observés.
- [ ] 3.4 Vérifier séparation Keycloak readiness Gatus, OIDC et état du workload Kubernetes
  (read-only kube-state-metrics ou source Talos authentifiée). Réconcilier la politique
  Access déclarée par chemin avec les règles Tunnel observées, sans assimiler le
  bypass OIDC limité à un défaut d'authentification machine. Recette négative admin/master.
- [ ] 3.5 Mettre à jour la politique de cycle de vie du catalogue Compose chaque semaine,
  avec produits documentés, LTS maintenues et statut explicite no-LTS. Ne pas
  confondre une PR Renovate avec plusieurs services affectés ni un job absent avec 0 PR.

- [ ] 3.6 Réception OWNER des slots de fan-out manquants (94 % signalés le 26/12) : identités, scope et cause disjointe stale/deadline/non observé, à comparer à la couverture du même snapshot. Données privées NOT_RUN. Le correctif UI distingue désormais le dénominateur de rotation et de couverture, sans double comptage.

- [x] 3.7 [CODE] Corriger les faux `none` Renovate pour les images YAML citées
  et les alias `docker.io` ; partager la normalisation avec les images du
  catalogue, ignorer les commentaires et les autres champs textuels.
  Preuve du 29/12 : nouveau test rouge (`none` au lieu de `pending`) puis
  28 tests PASS dans `test_service_version_drift.py`,
  `test_service_version_runtime_bound.py` et `test_runtime_version_drift.py`.
  Réception OWNER de la projection déployée NOT_RUN : accès privé absent de
  cette passe hors ligne ; propriétaire FastAPI, preuve attendue sous 1.2.
