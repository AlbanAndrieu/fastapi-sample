# Roadmap active — FastAPI Sample

> Réconciliation au **2026-12-02** · Source de vérité : ce fichier pour les travaux FastAPI **encore à réceptionner**. [Historique complet figé avant consolidation](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md). Ne pas ajouter de compte rendu de PR ou de résultats de tests ici : le commit, la PR, la CI, les runbooks et le registre d'incidents conservent ces preuves.

**États obligatoires** : `CODED` (fusionné), `TESTED` (tests au SHA exact), `DEPLOYED` (image/SHA observé), `ACCEPTED` (comportement constaté avec date et provenance). `NOT_RUN`, `DENIED`, `STALE`, `NOT_MONITORED` et absence de preuve ne signifient jamais `DOWN`. Une PR ouverte n'est pas `CODED` au sens fusionné.

## P0 — Priorités et critères de clôture

| ID / propriétaire | Prochain travail et état connu | Preuve de réception requise |
| --- | --- | --- |
| **H05 · F03/F09** — FastAPI pour projection, Compose pour collecte | **Couverture, fraîcheur, cohérence Cloud ↔ TrueNAS**. Relais HMAC des services activé et observé le 28/11 sur Cloud ; instantané historique : 217 services, 79 OK, 23 WARN, 6 FAIL, 7 SCHEDULED, 102 UNKNOWN. Ne pas présenter ces chiffres comme l'état actuel. La mémoire Redis et les classes `fresh/stale/pending` sont implémentées ; des services demeurent sans sonde | Après nouvelle mise en veille Cloud : `GET /api/ui/services` avec `boardState`, `catalogRevision`, même total que la distribution affichée, provenance et âge documentés ; aucune panne inventée pour les inconnus. [Preuves des sondes](runbooks/cloud-probe-evidence-coverage.md) |
| **H17 · F11** — FastAPI / Compose / Site Alban | Catalogue Backstage V2, suppression contrôlée des vues anciennes et intégration des consommateurs ; code V2 en place mais réception inter-dépôts partielle | Même `catalogRevision` et `entityRef` cohérents de Compose à FastAPI et Site Alban ; comparaison des services et des liens avant retrait d'une route legacy |
| **F01/F06** — FastAPI | Accueil `/`, états `scheduled`, représentation et revalidation sans clignotement, verrou OWNER. Correction du composant « Répartition des états » et tests DOM dans la branche UI du 28/11 ; **non déployé** | Affichage au premier chargement, en `fresh`, `pending`, `stale`, cache historique et perte réseau ; somme des cinq états égale à `services.length`, rendu mobile, lecture d'écran et aucun fetch privé anonyme. [Recette accueil](runbooks/home-operations-transition.md) |
| **H21 · F16** — FastAPI / Compose / Site Alban | FreshRSS → catalogue → prompt Langfuse `production` → LiteLLM `fastapi-qwen` → publication HMAC Cloud. Implémentation de `--probe-freshrss`, `--preflight`, `--publish` fusionnée via [#464](https://github.com/AlbanAndrieu/fastapi-sample/pull/464) ; correctif de quality gate suivi dans [#466](https://github.com/AlbanAndrieu/fastapi-sample/pull/466) | Sur image TrueNAS identifiée : ingress GReader `articles_received > 0`, classification acceptée sans données privées, `--publish` `state=published` et GET Cloud `/api/site/rss/v1` **HTTP 200** avec items, puis sélection opt-in Site Alban. Un `REJECTED` ne prouve aucune livraison. [Runbook RSS](runbooks/freshrss-ai-publication.md) |
| **F04 · CI de master** — FastAPI | Convergence des PRs et passage des contrôles requis. Les exécutions d'une PR ne valident pas `master` ni un déploiement | CI sur le **SHA exact** de la branche et de `master`, security gates non désactivées, aucune vérification pending/failed, décision de fusion explicite |

**H05/H17 — Suite Site V2 (29/11) :** CODED ; projection/relais testés localement
sur source exacte avec dépendances de providers simulées. Les vérifications
complètes de CI, L2/L3 et la recette de production restent NOT_RUN. FastAPI Cloud
et TrueNAS doivent être déployés au même contrat ; vérifier avec la clé SERVICE
autorisée `GET /api/site/health/v2` après un créneau de relais et après expiration
(900 secondes), comparer les refs/révision/observations à la santé locale
et aux cartes Site Alban. Contrôler aussi le cas HTTP public seul et une
révision divergente. Compose reste responsable des sources de collecte et du
catalogue ; FastAPI de la projection, Site Alban du rendu. Aucun nouveau réveil.

**H05 — Constat de cohérence du 30/11 (Cloud 1.48.2, TrueNAS 1.48.2, `app.query`) :**
le runtime TrueNAS du board concorde avec `app.query` (0 écart). Correctifs CODED/TESTED
de la branche `fix/health-sentry-talos-20261130` : Sentry n'est plus « UP » sur une simple
poignée de main TLS vers l'edge Cloudflare (sonde `GET /_health/`, redirection Access =
`unknown`) ; libellé Talos « control plane 1/1 » au lieu de « 1/3 VMs ». Résiduels :
(1) **FastAPI** — le chemin public Cloud ignore `lifecycle` (`planned`/`disabled`) : Joplin,
Keycloak, uptimekuma en `fail` sur Cloud et `unknown` sur TrueNAS ; le délai homelab de 12 s
est dépassé (`reconciled=false`) ; Talos et les services internes sont absents de la recherche
Cloud faute de projection TrueNAS. (2) **Site Alban** — la preuve TrueNAS est affichée
« historique · 95 min » et la vue Cloud en échec l'emporte (Hello Nginx, Immich, Joplin
« En échec ») ; trouver pourquoi l'instantané TrueNAS n'arrive pas. (3) **Compose** — Apps
`observed_only` : akvorado, clamav, code, hermes-agent, home-assistant, kasm-workspaces, lidarr.
Preuve : même `health-board` Cloud/TrueNAS sur les 26 services publics (états identiques ou
écart expliqué par la vue), page `/fr/truenas` avec preuve TrueNAS de moins de 15 min.
Suite du 30/11 (soir) : sur FastAPI Cloud, Sentry vise le SaaS (`SENTRY_DSN`) pour la santé et
l'envoi ; le DSN self-hosted est réservé au homelab. Le DSN self-hosted passe par la sonde edge
partagée `_probe_http_edge_evidence` (anonyme puis Service Token Access, zone `albandrieu.com`) sur
`/_health/`, avec `destination` (schéma/hôte/port, sans clé). Vérifié : TrueNAS et workstation DOWN
(`172.17.0.24:9005`, App arrêtée), Cloud simulé UP sur `*.ingest.us.sentry.io` ; **Cloud réel
NOT_RUN** jusqu'au déploiement. (4) **Compose** — l'entité `talos` déclare encore
`operational-state: disabled` (« VMs stoppées depuis le 28/11 ») alors que `taloscp01` tourne :
la ligne de service reste `unknown` tandis que le check `vm.query` est `ok` ; passer à `active`
dans `catalog/catalog-info.yaml` (checkout Compose occupé par d'autres modifications).

**H05 / F01 — Optimisation du tableau de santé (02/12, 19:52 CET) :** CODED et
TESTED en local sur la base `39245f9b` (FastAPI 1.49.2) et depuis le poste vers
le LAN TrueNAS. L'instance locale passe de `pending` à `fresh` en 2,59 s
(143 lignes, délai homelab respecté). Prometheus, Gatus et Sample déployé
(version HTTP 1.49.1) répondent en HTTP 200 sur leurs routes de disponibilité.
Les métriques du tableau viennent du Prometheus réel (1 signal sur 6,
`degraded`, repli Gatus `raw_prometheus_up`). Sur le même instantané, le p95
de la projection publique en mémoire passe de 459 à 328 µs (600 lectures par
variante). Révision Backstage V2 lue par l'instance locale :
`sha256:8e8ece3668abe72a7dd703cfa198737e1165334b3d8f3efe1d671d085fe930a8`.
Le SHA de l'image déployée reste à confirmer.

**Recette restante (FastAPI / opérateur TrueNAS) :** `app.stats` authentifié
NOT_RUN. SSH refuse la clé disponible et l'identité observateur n'est pas
configurée dans l'instance locale. Avec l'identité en lecture seule
(`APPS_READ`) et l'image identifiée, ouvrir deux lectures concurrentes
de `/api/topology-telemetry` au cache froid et contrôler l'échantillon
`truenas_app_stats`, la durée de collecte et la fermeture de l'abonnement.
Cloud et déploiement du correctif NOT_RUN.

## P1 — Fiabilité, sécurité et budget

| ID | Travail restant | Critère d'acceptation |
| --- | --- | --- |
| **F02** | FinOps FastAPI Cloud : réduire les réveils, les probes coûteuses et conserver l'historique Redis côté serveur | Chronologie cold/warm/revisit, volumes de GET et consommation mesurés sur le plan actif, aucune sonde LAN depuis Cloud |
| **H14 · F07** | Métriques CPU/RAM/disque/réseau OWNER et heatmap ; cAdvisor n'est pas une source fiable lorsqu'il est désactivé | N'afficher que les séries cAdvisor réellement présentes, les valeurs ZFS correctement identifiées et les Apps via source `app.stats` approuvée ; jamais 0 à la place de l'absence de mesure |
| **F05/F12/F13/F14** | DNS/Access, états attendus, fenêtre nocturne, pfSense retiré et Freebox active | Contrôles de sécurité refusés ou retirés en gris/rose ; `scheduled` distinct de `fail`, aucune sonde pfSense active et aucune URL LAN en public. [Transition Freebox](runbooks/freebox-edge-cutover-20261121.md) |
| **H13 · F10** | ZAP, Nuclei, Trivy et remontée DefectDojo | Artefacts datés, vulnérabilités catégorisées, accès secrets minimaux, aucune confusion entre `not executed` et `clean` |
| **F08** | Démarrage, pression mémoire / I/O et durée des contrôles | Prometheus `nabla_startup_phase_duration_seconds`, latences et journal datés du runtime ; changements de workers après vérification |
| **F15/F17/F18** | GitHub App et approbations, edge Freebox, intégrations Slack/MCP. MCP Open WebUI (`search_alban_profile`, `search_bababou`, `triage_homelab_rss`, `searxng` via LiteLLM) **DEPLOYED** le 28/11 sur Sample TrueNAS 1.46.0 ; `triage_homelab_rss` répond 503 tant que l'owner n'a pas posé `FRESHRSS_RELEVANCE_AUTH` (compte GReader dédié, [runbook RSS](runbooks/freshrss-ai-publication.md)). **RSS — état 30/11 20:30 : publié.** Prompt `nabla-homelab-rss-relevance` publié dans Langfuse
self-hosted (v1, `production`, source `config/prompts/`). Le cron Compose `fastapi-rss-publish` est
limité à la fenêtre de nuit (`17 1-6 * * 1-6`), appliqué sur TrueNAS (job 19) et versionné dans
la branche Compose `fix/rss-cron-night-window-20261130`. Le filtre n'abandonne plus le lot pour une
réponse hors contrat (raison de 331 caractères observée) : l'article est écarté, la raison bornée
à 300. Test TrueNAS avec ce filtre : `published` (1 article), `GET /api/site/rss/v1` **HTTP 200**.
Limites connues : la clé virtuelle LiteLLM est limitée à 5 req/min et Ollama refroidit (premier appel
> 12 s) ; aucune publication le dimanche (pas de fenêtre), donc flux vide de dim. 06:17 à lun. 01:17
(TTL 24 h). Preuve restante : log cron de nuit `published` avec l'image déployée. **Historique (29/11, preflight `configuration_incomplete`)** : `GET /api/site/rss/v1` = 503 `unavailable` (aucun lot Redis). Bloquants owner : `FRESHRSS_RELEVANCE_AUTH` et `TRUENAS_FEDERATION_SECRET` absents du conteneur Sample, `LANGFUSE_BASE_URL` vaut encore `http://localhost:3000` dans `/mnt/cpool/secrets/runtime/fastapisample/.env` lu par l'App `sample` (refusé ; viser `http://172.17.0.24:3000` puis redéployer) ; les deux secrets manquent aussi au manifeste `nabla/prod/fastapisample` de nabla-compose ; aucune planification de `rss_relevance_live --publish` (lots expirés après 24 h). Preuve : preflight `ready_for_live_validation`, puis `--publish` → `published`, puis `/api/site/rss/v1` 200 avec `items` | Autorisations explicites, HMAC / scopes vérifiés et tests négatifs ; ne pas activer les chemins d'écriture sans recette. Open WebUI : « qui est Alban ? », une question juridique sur Bababou et « trie mes flux RSS » répondent avec leurs sources et URL |

## P2 — Architecture et dette résiduelle

- **RoutePolicy / ASGI / JWT / MCP** : tester signature, issuer, audience, JWKS indisponible, WebSocket/A2A et refus avant une activation générale du mode strict ; aucune ouverture OWNER pour corriger l'UI.
- **Qualité et agents** : règles communes dans [AGENTS.md](../AGENTS.md), contexte local borné et un seul run L1 ciblé avant L2/L3 ; éviter les scans redondants et les PR concurrentes sur les mêmes fichiers.
- **Refactoring ciblé** : `home-operations.js`, `home-operations-model.js` et les diagnostics API restent de gros modules. Extraire uniquement si une mesure de coût, un test ou un défaut le justifie ; ne pas interrompre H05/H17 pour une réduction esthétique.
- **IPv6 Netgear/Freebox** : différé par décision opérateur. Plan et activation dans la [roadmap Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap.md), pas de changement réseau depuis FastAPI.

## Livraison et responsabilités

Pour toute clôture : noter **SHA, image, environnement, date, identité de la sonde, résultat attendu/réel**. Le code seul ne rend pas une tâche `ACCEPTED`. Le portail Homelab inter-dépôts et son ordre relèvent uniquement du [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md). Le [backlog historique](engineering-backlog.md) est une archive de propositions, **pas** une seconde liste de priorités.

- Opérateur : [Runbooks indexés](README.md) et [incidents](incidents.md).
- Déploiement TrueNAS, Freebox, secrets, Prometheus : [nabla-compose](https://github.com/AlbanAndrieu/nabla-compose).
- UI Site Alban et consommateur RSS : [nabla-site-alban](https://github.com/AlbanAndrieu/nabla-site-alban).

## Décisions terminées — ne pas rouvrir sans régression

L'ancienne météo de la racine est déplacée à `/demo/sensors` ; catalogue V2 et séparation public/OWNER sont codés, non une acceptation automatique ; pfSense n'est plus l'edge ; un échec de sonde autorisée est distinct d'un refus Cloudflare ; les données historiques sont identifiées comme telles. Les validations de PR et chronologies du 10/10 au 28/11 ne sont plus copiées dans cette roadmap : [historique immuable](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md).
