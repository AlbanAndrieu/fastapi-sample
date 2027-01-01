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

## 4. REL-01 — Releases, LTS, FreshRSS, OpenCVE et bots

Extension demandée le 31/12/2026, indépendante de la réception runtime
historique de H17 ; ne pas recoder le rapport versions existant. Les tâches
4.2 à 4.7 sont testables hors ligne sur fixtures de contrat ; réception
des métadonnées et collecteurs réels sous 4.8. Voir la conception REL-01.

- [x] 4.1 Relever les sources de départ dans Git et identifier les écarts
  (preuve : conception REL-01 au 31/12 ; 20 flux Releases OPML, absence de
  flux dédiés notamment Keycloak/Grafana/Prometheus/Redis/Garage/NetBox/
  DefectDojo, OpenCVE logiciel ≠ notifications CVE, métadonnées upstream
  insuffisantes). Aucune preuve d'abonnement réel.
- [x] 4.2 [CODE] Étendre le contrat versionné du comparateur existant :
  modèle de preuves par composant, politiques LTS/SemVer/CalVer/éditeur,
  révision, provenance, poids déterministe des quatre couleurs et raisons
  cumulées. Tests unitaires de toutes les couleurs, EOL, tags flottants,
  identités ambiguës, multi-images, CVE critique avec/sans patch, erreur +
  urgence, aucune PR et no-LTS explicite.
  **31/12 CODED/TESTED** : `service_release_evidence.py` v1, 7 tests
  unitaires avec sous-cas, typage ciblé PASS. Aucun branchement OWNER/UI
  avant 4.3–4.7 ; provenance et collecteurs réels NOT_RUN.
- [x] 4.3 [CODE] [AFTER:4.2] Consommer les releases upstream déclarées
  (GitHub ou source éditeur approuvée), comparer le runtime et la cible,
  gérer préreleases, pagination, erreurs, limite de requêtes et cache
  mutualisé par repo/politique. Tester slug de déploiement vs upstream,
  tags atypiques, 403/429, release incompatible et révision divergente.
  **01/01 CODED/TESTED** : collecteur privé `service_release_upstream.py`,
  12 tests sur MockTransport ; 2 flux éditeurs strictement autorisés ; cache et
  budgets bornés. Formats réels, politiques par composant, couverture et
  intégration OWNER (4.6/4.8) NOT_RUN ; aucune collecte runtime activée.
- [x] 4.4 [CODE] [AFTER:4.3] Réutiliser l'adaptateur FreshRSS GReader
  lecture seule : rapport attendu/OPML/abonnements/collecte/événements
  Releases, déduplication et couverture par produit et service ; identifier
  les flux manquants ou désynchronisés. Adapter une preuve structurée
  OpenCVE reçue de Compose, rapprochement exact produit/version/CVE/fix.
  Tester flux calme, manquant, mauvais repo, retard, doublon et erreur,
  OpenCVE logiciel vs véritable avis, CVE non applicable et déjà corrigée.
  **01/01 CODED/TESTED** : inventaire GReader privé et borné,
  corrélateur `service_release_rss.py` et contrat de réception des preuves
  de refresh/retention et d’applicabilité OpenCVE ; 13 tests hors ligne.
  Compose #923 produit uniquement un digest CVE ; export structuré, transport
  authentifié et recette des abonnements/collectes réels NOT_RUN (4.6/4.8).
- [ ] 4.5 [CODE] [AFTER:4.4] Compléter les preuves Renovate existantes
  avec Dependabot, contrôle effectif de scan/coverage et PR liée au
  manifeste et au composant. Tester bot absent/désactivé, scan périmé ou
  échoué, quota, approbation différée, PR non pertinente, PR existante avec
  scan échoué, gestionnaire explicitement N/A.
- [ ] 4.6 [CODE] [AFTER:4.5] Étendre le DTO OWNER
  `/api/homelab/versions` et les compteurs ; intégrer sources et résultats
  au cache/transport signé existants, sans accès direct Cloud→LAN. Tests
  API/ACL, pagination, cache et budget ; pas de fuite ni de succès en
  absence de preuve.
- [ ] 4.7 [CODE] [AFTER:4.6] Ajouter Release à la phase Service de
  `api-health-ui-probe-grid.js` et lier au rapport mutualisé Versions ;
  ajouter le violet et les libellés accessibles, liens sûrs, explications,
  compteurs de couverture RSS et détail des erreurs ; tester les priorités,
  couleurs en clair/sombre, lien absent ou dangereux, rafraîchissement,
  mobile, expiration, purge OWNER, absence de requête par carte et
  indépendance des autres sondes.
- [ ] 4.8 **Compose / RUNTIME_WAIT (LAN/SSH/OWNER)** : transmettre et
  réceptionner le mapping upstream/LTS/produits OpenCVE/gestionnaires
  attendu pour chaque composant (générateur V2, pas de modification
  manuelle du snapshot). Réconcilier `config/freshrss/opml/releases.opml`
  et `security-alerts.opml`, fournir les vraies notifications OpenCVE
  sous forme de flux privé si nécessaire, vérifier les abonnements et
  observations de collecte ; prouver la cadence effective des bots et les
  budgets. Reçu au SHA côté Compose, catalogRevision identique ; pas
  d'import ni d'activation implicites.
- [ ] 4.9 **RUNTIME_WAIT (OWNER)** : relever sur Cloud et TrueNAS la
  révision et le SHA/image, les composants/versions/URLs et états,
  la couverture des flux réels (liste exacte des manquants) et les
  contrôles de bots. Recetter visuellement les quatre états sur données
  contrôlées, sans déclencher de CVE ni panne réelle ; relever refus
  anonymes, fraîcheur et rollback. Valider OpenSpec strict, gates L1/L2/L3
  et consigner CODED/TESTED/DEPLOYED/ACCEPTED séparément.
