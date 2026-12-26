# Tâches — UI OWNER, reprise et observabilité — RUN-01/F01/F06/F02/F08/H14/F07

## 1. Résidus à réceptionner

- [ ] 1.1 Recetter première visite, retour mobile après veille, reconnexion et cache pending/stale/scheduled en navigateur autorisé.
  - [x] 1.1a [CODE] Reprise réseau sans changer d'onglet : l'accueil Cloud ne relisait plus après son unique relance à 15 s, et `/api` ignorait le retour du réseau s'il suivait de moins de 5 s un échec. Corrigé (`home-operations.js`, `api-public-services.js`), CODED/TESTED.
  - [x] 1.1b Première visite anonyme, bureau et mobile (Pixel 7 émulé), Cloud 1.93.0, 24/12/2026 00:25 UTC, `scripts/check-public-ui-browser.mjs` : cinq états = total (138), aucun appel OWNER, ni erreur ni débordement ; réseau coupé → tout `UNKNOWN`, aucune panne. Reçu global `FAIL` (22/24) : les deux reprises de 1.1a ; 24/24 avec les fichiers du correctif (`--local-assets`), qui n'est pas une preuve de déploiement.
  - [x] 1.1c Reçu Cloud 1.95.0 (`deployment_id` `9c6db091-dfd0-42fc-a20b-86c451cb701f`), 24/12/2026 11:05 UTC : `scripts/check-public-ui-browser.mjs` → `verdict: PASS`, `assets: deployed`, 24/24, dont 1.1e. Sur 1.94.2 : 23/24, défaut 1.1e.
  - [x] 1.1e [CODE] Défaut trouvé par 1.1c : `/api` laissé ouvert et visible affichait « Current » sans limite, Cloud ne relisant pas seul. Libellé « historique » après 90 s, sans lecture ajoutée (`api-public-services.js`). Le script attendait `UNKNOWN`, vrai seulement si le tableau était déjà périmé ; il exige maintenant `UNKNOWN` ou un dernier état inchangé et annoncé historique. CODED/TESTED : 24/24 avec `--local-assets`.
  - [ ] 1.1d **RUNTIME_WAIT (LAN)** TrueNAS : même commande avec `--base-url http://172.17.0.24:8091`. Restent hors script : veille d'un vrai téléphone, états `pending`/`scheduled` réels et session OWNER.
- [ ] 1.2 Valider le rendu OWNER de RUN-01 sur image réelle, Running True/False/Unknown et unmappedNotRunning.
- [ ] 1.3 Mesurer cold/warm/revisit, coût Redis, RAM/I/O et phases de démarrage sans créer de probes LAN.
  - [x] 1.3a Mesures anonymes Cloud 1.93.0, 24/12/2026 05:22 UTC, instance chaude, Chromium, une mesure par cas : `/` première visite TTFB 223 ms, premier affichage 424 ms, 9 requêtes ; `/api` TTFB 150 ms, premier affichage 1 120 ms, 28 requêtes, 47 Ko. Au retour, aucun fichier repris du cache : `/api` 980 ms, 28 requêtes.
  - [x] 1.3b [CODE] Cloud remplace `no-store` par `public, max-age=14400` sur `.js`/`.css`, et les 135 imports relatifs n'étaient pas versionnés : hors Chromium (qui revalide à cause de `Pragma`), une page neuve pouvait charger des modules de la version précédente pendant 4 h. Fichiers servis sous `/api/assets/r-<empreinte>/` en `immutable` (`nabla/api/ui_assets.py`) ; en local, retour sur `/api` : 26 fichiers sur 28 repris du cache. CODED/TESTED. Rollback : revert, l'adresse sans empreinte reste servie.
  - [x] 1.3c Reçu Cloud 1.94.x, 24/12/2026 10:05 UTC, Chromium, une mesure par cas : au retour, tous les fichiers repris du cache (`/` 6 sur 6, `/api` 26 sur 26) ; premier affichage `/` 260 → 148 ms, `/api` 884 → 156 ms. Le bord sert `public, max-age=31536000` sans `immutable` : une actualisation manuelle peut revalider. Firefox et Safari NOT_RUN.
  - [x] 1.3f Import de `nabla.main` avec les groupes de dépendances du Dockerfile, hors ligne, 24/12/2026 (deux lancements après un premier à cache froid) : environ 3,5 s, dont 2,2 s d'imports avant `create_app`, 0,5 s de routeurs et 0,8 s de MCP. Aucun import dominant : pas de refactoring. `rfc3987_syntax` (~0,65 s) ne vient que du groupe `dev`, absent de l'image TrueNAS ; groupes installés par Cloud non vérifiés.
  - [ ] 1.3d Démarrage à froid Cloud (instance éteinte), non provoqué ici : mesurer au premier accès du matin.
  - [ ] 1.3e **RUNTIME_WAIT (LAN)** Coût Redis, RAM et I/O sur TrueNAS.
  - [x] 1.3g [CODE] Tableau public, 24/12/2026 13:36 UTC : 10 `warn`, 1 `fail`, 28 `unknown`. FastAPI lit les moniteurs Gatus déclarés par `albandrieu.com/status-source: gatus:<service id>` (Prometheus, `min` : un moniteur en échec n'est jamais masqué) et reconnaît un conteneur ponctuel terminé d'après le type Backstage `job`. CODED/TESTED ; déclarations dans nabla-compose.
  - [x] 1.3g-bis [CODE] Bitcoin Core (nuit seulement, confirmé par le propriétaire le 24/12) restait `unknown` : arrêté, il ne laisse aucune ligne. Une App de nuit active sans ligne est `scheduled` hors créneau, et rien n'est inventé pendant le créneau. AdGuard Home, arrêté volontairement, passe `disabled` dans nabla-compose. CODED/TESTED.
  - [ ] 1.3h **RUNTIME_WAIT (LAN)** Après fusion des deux dépôts et déploiement TrueNAS : `curl -s https://fastapi-sample.fastapicloud.dev/api/ui/services | jq '.services|group_by(.state)|map({(.[0].state):length})|add'` ; attendu : jusqu'à 19 `unknown` et 2 `warn` de moins, un moniteur Gatus en échec donnant `fail`.
  - [ ] 1.3i **RUNTIME_WAIT (LAN)** Cause des autres `warn` (FreshRSS, Gatus, Homarr, KaraKeep, LanguageTool, Plumber API ; Gatus MCP et Plumber en héritent peut-être) : en session OWNER, lire l'état direct, interne et TrueNAS de chaque ligne.
- [ ] 1.4 Rapprocher CPU/RAM/ZFS et Prometheus avec l'inventaire hôte/service et les sources datées.

## 2. Contrôle et clôture

- [x] 2.1 Valider `openspec validate verify-ui-runtime-observability-p1 --strict` avec le CLI épinglé. Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.

## 3. Drill-downs opérateur et preuve Keycloak (25/12/2026)

- [x] 3.1 [CODE] Préserver l'état ouvert **et fermé** des sections par identité stable pendant les rafraîchissements, y compris les groupes critiques, les sous-sections de sondes, les tiroirs de service et les panneaux de plateforme. Un filtre nouvellement choisi peut révéler son résultat une fois, pas à chaque poll.
- [x] 3.2 [CODE] Afficher le scrape natif Keycloak à partir de `up{job="keycloak"}`, sans assimiler absence de série et panne. Invalider les anciennes observations TCP lorsque leur cible interne a changé ; synchroniser le catalogue canonique Talos.
- [ ] 3.3 **RUNTIME_WAIT (LAN/OWNER)** Recevoir sur la version déployée : fermeture manuelle de chaque catégorie pendant au moins deux cycles, données Keycloak fraîches et distinction entre TCP, readiness et scrape. La persistance est limitée à la page ouverte ; une nouvelle navigation réinitialise les valeurs par défaut.

## 26/12 — stabilité des preuves, recherche et largeur des cartes

- [x] [CODE] Projeter les environnements HTTPS externes explicitement déclarés dans V2 (sites Alban/Bababou), sans créer de route pour une application LAN ni déduire une exposition à partir d'un lien GitHub ; indexer les identifiants, noms, URLs et chemins de recherche.
- [x] [CODE] Distinguer une application Access orpheline d'une route Tunnel ou d'une réponse HTTP publique ; ne pas joindre deux services par le seul IP TrueNAS ; reconnaître les endpoints API effectivement observés, sans requête sur un endpoint inventé.
- [x] [CODE] Conserver un verdict Policy historique entre échantillons, avec invalidation manuelle et à la fermeture de session ; sortir la grille de la colonne de télémétrie et laisser les chemins de sondes se replier.
- [x] [CODE] Lire l'historique Redis OWNER même lorsque la collecte est partielle ; montrer les états LAN/WAN historiques sans les promouvoir en preuves vivantes ni persister de données OWNER sur le navigateur.
- [ ] **RUNTIME_WAIT (LAN/OWNER)** Vérifier l'éventuel objet Access/Tunnel résiduel LiteLLM côté Cloudflare (hostname exact et origine), la présence des deux sites avec q=Alban, les régressions mobile/desktop et le rafraîchissement/purge.
- [ ] Mesurer cold/warm/revisit (p50/p95 du premier verdict et de la couverture), et étendre si nécessaire la projection Redis aux preuves minimales par protocole avec révision, TTL et portée OWNER ; jamais de télémétrie privée dans localStorage.


## Correctifs OWNER du 26/12/2026 (CODED / TESTED UI hermétique)

- [x] Conserver le répertoire public dans un panneau replié après la première observation détaillée réelle ; une réouverture manuelle survit aux rafraîchissements.
- [x] Supprimer le changement de densité du filtre déclenché par le scroll, utiliser le choix explicite et un défaut compact sur mobile.
- [x] Une seule projection des sondes par phase Network / Edge / Service : icônes + état, liens HTTP/API/Cloudflare/Gatus/Prometheus/politique lorsqu'une destination sûre est disponible, toutes les colonnes sur la largeur de la carte.
- [ ] RUNTIME_WAIT : valider session Keycloak réelle, défilement/veille sur téléphone et première peinture cache froid/chaud sur le SHA déployé. Aucun accès LAN/OWNER dans cette passe.


## Inventaire stable et applicabilité des sondes — 26/12/2026

- [x] Conserver les identifiants de routes du catalogue entre échantillons partiels, les nœuds DOM et l'ordre indépendant de la sévérité ; remplacer l'inventaire à la nouvelle révision fraîche.
- [x] Conserver le dernier verdict pendant 180 secondes avec marqueur historique ; expirer vers Unknown, garder la carte ; invalider explicitement ou à la perte de session. Pas de stockage navigateur privé supplémentaire.
- [x] Différencier hébergement externe Vercel et ingress direct homelab ; afficher Tunnel/Access/Token N/A hors homelab sauf dérive observée.
- [x] Distinguer preuves API HTTP, Redis natif, S3 authentifié, TCP et TLS. GET borné uniquement pour un chemin API déclaré ; pas de déduction de succès depuis un port ouvert.
- [x] Audit de couverture statique des 102 routes : [rapport](../../../docs/catalog-probe-coverage-20261226.md).
- [ ] **RUNTIME_WAIT** : comparer trois refreshs OWNER consécutifs, vérifier Redis/Garage/Gatus, HTTP/TLS Vercel, et les cibles Gatus/Prometheus non échantillonnées ; mesurer les latences cache. Aucun changement de runtime ni activation de relais.
