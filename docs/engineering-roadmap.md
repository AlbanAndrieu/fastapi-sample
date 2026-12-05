# Roadmap active — FastAPI Sample

> Réconciliation au **2026-12-05** · Source de vérité : ce fichier pour les travaux FastAPI **encore à réceptionner**. Base vérifiée : `master` `8405d5e5`. [Historique complet figé avant consolidation](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md).

États obligatoires : `CODED`, `TESTED`, `DEPLOYED`, `ACCEPTED`.
`NOT_RUN`, `DENIED`, `STALE`, `NOT_MONITORED` et preuve absente ne signifient jamais `DOWN`.

## P0 — Priorités et critères de clôture

| ID / propriétaire | Travail restant / statut vérifié | Preuve de réception requise |
| --- | --- | --- |
| **H05 · F03/F09** — FastAPI + Compose | Couverture Cloud ↔ TrueNAS : optimisation tableau santé fusionnée, comparaison live encore `NOT_RUN`. | Lire `GET /api/ui/services` au SHA déployé (Cloud+TrueNAS), consigner `boardState`, `catalogRevision`, âge des observations et expliquer chaque écart des 26 services publics. [Runbook](runbooks/cloud-probe-evidence-coverage.md). |
| **H17 · F11** — FastAPI + Compose + Site | Contrat Backstage V2 présent ; retrait des anciens consommateurs non démontré. | Rapprocher `entityRef`, `catalogRevision`, statut et ressource hôte entre les trois dépôts ; test négatif sur révision divergente avant retrait legacy. |
| **F01/F06** — FastAPI | Correctifs performance accueil fusionnés ; recette navigateur/mobile et prod encore `NOT_RUN`. | Recette DOM+navigateur : rendu initial depuis cache, reprise après veille/perte réseau sans clignotement ; refus OWNER visible et distinct d'une panne. [Runbook](runbooks/home-operations-transition.md). |
| **H21 · F16** — FastAPI + Compose + Site | Pipeline FreshRSS→Langfuse→LiteLLM→Cloud vu une fois ; fraîcheur courante non prouvée. | Prouver `articles_received>0`, publication `state=published` et `GET /api/site/rss/v1` 200 avec items dans le TTL ; tester expiration, auth absente et dimanche. [Runbook](runbooks/freshrss-ai-publication.md). |
| **F04/H13 · F10** — FastAPI + Compose | Gates sécurité : Trivy suit `tar@7.5.22` (#483), ZAP TrueNAS a été refusé (403 Cloudflare Access), remédiation incomplète. | Corriger dépendances `tar@7` avec lockfile et tests, puis valider ZAP (policy + secrets `dast-truenas`) sur SHA exact sans contournement. |
| **F04 · suivi master** — FastAPI | Le suivi #355 reste ouvert ; état à confirmer sur la tête réelle de `master`. | Vérifier checks requis + pipeline `master_red_issue.py` sur le dernier SHA ; garder `NOT_RUN` tant qu'une preuve manque. |

## P1 — Fiabilité, sécurité et budget

| ID / périmètre | Prochain incrément contrôlé | Preuve d'acceptation |
| --- | --- | --- |
| **F02** — FinOps Cloud | Mesurer cold/warm/revisit, GET redondants, cache et revalidation conditionnelle. | Chronologie datée, volumes/latences, alerte sur coût mesuré (pas estimé). |
| **H14 · F07** — télémétrie OWNER | Compléter CPU/RAM/disque/réseau/ZFS ; signaler explicitement les sources indisponibles (`cAdvisor`, `app.stats`). | Sources Prometheus/TrueNAS vérifiées ; absence de donnée = indisponible, jamais zéro. |
| **H10/H04 · Operational Profiles** — FastAPI + Compose | DTO preview v1 `CODED/TESTED` (05/12) ; UI/API OWNER et collecteur privé restent à intégrer. | Vérifier collecte authentifiée liée à `catalogRevision/operatorRevision/profileRevision`, cache privé, refus anonyme/cloud, révisions divergentes, et recette mobile. [Compose #503](https://github.com/AlbanAndrieu/nabla-compose/pull/503). |
| **F05/F12/F13/F14** — réseau | Conserver edge Freebox, DNS/Cloudflare Access, statuts `scheduled` distincts des pannes ; IPv6 reste différé côté Compose. | Contrôles ACL négatifs, aucun endpoint LAN publié. [Runbook](runbooks/freebox-edge-cutover-20261121.md). |
| **H13 · F10** — chaîne de scans | Stabiliser ZAP, Nuclei, Trivy, Prowler, import DefectDojo et classifier `failed/denied/not executed/clean`. | Artefacts datés (SHA/image/timeout), aucun secret exposé. |
| **H13 · F10b** — security-audit run-1 | Deux pistes `NEEDS_VALIDATION` liées à `OPS_ROUTE_POLICY_STRICT=false` (`tavily_route`, CRUD notes). | Tests anonymes 401/403/429 sur routes sensibles et validation owner des variables de coût ; run `standard` requis avant clôture. |
| **AISEC-01** — évaluation sécurité modèle | Pilote déployé ; contrats HTTP/MCP passés ; cas sémantiques et site encore bloqués (`semantic_review_disabled`, checkpoint Vercel). | Décision owner sur exemption ciblée `/api/support-chat`, puis revue humaine avec trace/digest. [Runbook](runbooks/model-security-eval-pilot.md). |
| **H16 · ADR-0001** — broker identité | Device flow `CODED/TESTED` ; validation live Keycloak/Entra et retrait ROPC restent `NOT_RUN`. | Jeton Entra accepté sur `/keycloak/protected`, jeton étranger refusé ; validation locale JWKS (`iss/aud/exp/azp`). |
| **Inventaire (lié H17)** | Raccorder catalogue V2 aux actifs physiques/virtuels via NetBox/Scanopy/ntopng sans renommer les référentiels. | IDs stables, liens hôte→service et provenance documentée ; ressource non identifiable = `unknown`. |
| **F08** — budget runtime | Mesurer démarrage, mémoire, I/O et coût d'agrégation. | Séries `nabla_startup_phase_duration_seconds` datées et comparaison avant/après. |
| **F15/F17/F18** — intégrations | GitHub App, Slack/Apprise, MCP Open WebUI et edge Freebox en moindre privilège. | Tests scopes positifs/négatifs, budget LiteLLM, aucun secret en logs. |
| **AISEC-02** — comparaison locale/GPT/Claude | Préflight des clés prêt ; exécution live multi-modèles à faire sur workstation (un modèle GPU à la fois). | Campagnes `--preflight`, `--live --keep-review`, `--tool-contract` avec modèle réel, digest, latence, coût et revue humaine. |
| **AISEC-03** — périmètre métier | Banc bénin/support + juge local prêts ; exécution live et export Langfuse à produire. | Campagne `--preflight --support-scope --judge --langfuse` puis `--live`, avec couverture, accord humain/juge, p50/p95 et coûts. |

## P2 — Architecture et dette résiduelle

- **RoutePolicy / ASGI / JWT / MCP** : compléter les cas d'échec (JWKS indisponible, audience, WebSocket/A2A) avant activation stricte.
- **Refactoring ciblé** : `home-operations.js`, `home-operations-model.js`, diagnostics API ; uniquement avec mesure ou régression reproductible.
- **Qualité agent** : L1 ciblé puis L2/L3 selon capacité locale ; GitHub-only = `NOT_RUN` assumé.
- **IPv6 Netgear/Freebox** : différé (pilotage Compose).

### H04 / H13 — VM sandbox, revue crypto, export

- **VM sandbox** : planifiée, runtime `NOT_RUN` ; exécution uniquement sur workstation avec preuve d'isolation, absence LAN/WAN/secrets, et restauration validée.
- **Talos/GPU** : différé (décision architecture Compose).
- **Crypto classique/PQ** : revue source faite ; validation runtime/FIPS `NOT_RUN` (preuves privées opérateur requises).
- **Traçabilité export** : pilote `TESTED` ; réimport sans doublon et publication d'artefacts assainis à valider côté Compose.

## Livraison et responsabilités

Clôture d'item = **SHA code + image déployée + environnement + date + point de vue sonde + résultat attendu/réel**.
`CODED` ≠ `ACCEPTED`.

- **FastAPI** : API, projections, tests, lecture publique assainie et OWNER.
- **Compose/TrueNAS** : sources, secrets, déploiement, DNS/Access, Prometheus, inventaire physique.
- **Archives & portefeuille** : backlog historique `engineering-backlog.md` et priorisation inter-dépôts via `roadmap-portfolio.md`.
- **Site Alban** : rendu consommateur catalogue/health/RSS.

## Décisions terminées — ne pas rouvrir sans régression

La météo racine est déplacée vers `/demo/sensors` ; catalogue V2 et séparation public/OWNER sont codés ; pfSense n'est plus l'edge ; un refus Cloudflare n'est pas une panne. Les détails historiques restent dans l'[historique immuable](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md).
