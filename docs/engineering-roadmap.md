# Roadmap active — FastAPI Sample

> Réconciliation au **2026-12-16** · Source de vérité des tâches FastAPI à réceptionner.
> Ordre validé le 13/12 : **H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18**.
> La passe FastAPI commence par le **préflight H05**, sans avancer H05 devant H17 dans le [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md).

## Règles de réception et nettoyage

**Traçabilité OpenSpec :** [index des chantiers actifs](../openspec/README.md). Les exigences et tâches non closes résident dans les changements associés ; la roadmap conserve priorités, preuves, dépendances et états de réception.

`CODED` = code versionné ; `TESTED` = tests réussis au SHA ; `DEPLOYED` = image/digest effectivement observés ; `ACCEPTED` = recette indépendante, datée et réussie. Fusion Git, CI verte, `STALE`, `DENIED`, `SKIPPED` et `NOT_RUN` ne sont pas interchangeables. Pas de `DOWN` ou `OK` inféré d'une sonde absente. La preuve inclut heure UTC, environnement, SHA/image, `entityRef`, `catalogRevision`, provenance, résultat attendu/réel et rollback.

**Suppression du backlog actif :** ne pas rouvrir les changements de code déjà fusionnés. Les tests de réception manquants demeurent sous leur porte Hxx ; les PR et incidents historiques ne constituent pas une deuxième liste de tâches. [Archive de référence](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md) · [Détails 13/12](archive/2026-12-13-fastapi-p1-and-h05-h17-h13-evidence.md) · [Backlog archivé](engineering-backlog.md).

## P0 — Portes ouvertes, en ordre d'exécution local

| File / livrable | Propriétaire, blocage vérifié | Prochaine preuve de sortie |
| --- | --- | --- |
| **H05 · F03/F09 — préflight FastAPI** | **ACCEPTED** | **Accepté par le propriétaire le 18/12** sur la mesure de fidélité 109/109 du 16/12 (écarts restants = bascules TrueNAS expliquées et corrigées par #568), sans nouvelle double vue `fresh`. Résiduels (propriétaire FastAPI) : échec du relais du 17/12 21:00 non expliqué → preuve : journal `public_status_relay_storage_failed` (#575, 1.74.3) au prochain raté ; `TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE=true` (nabla-compose#627) en attente de décision du propriétaire. [Recette](runbooks/cloud-probe-evidence-coverage.md). |
| **H17 · F11 — réception V2 inter-dépôts (priorité globale 1)** | **Compose** produit ; **FastAPI** projette ; **Site Alban** consomme. Les DTO V2, la garde de révision et les contrôles versions/LTS/Renovate sont codés, non reçus en production ; lecteurs V1 FastAPI recensés le 17/12 : aucun ; même `catalogRevision` sur Compose, Cloud, TrueNAS et Site, ACL 401 ([reçu](site-architecture-catalog-handoff.md#reçu-h17--révision-et-acl-17122026)). **19/12** : FastAPI Cloud et TrueNAS en **1.76.2**, même `catalogRevision` sur les quatre vues, ACL 401 ([reçu](site-architecture-catalog-handoff.md#reçu-h17--même-version-fastapi-19122026-0012z)) ; reste le reçu OWNER, les digests d'image et le rollback. Couverture recensée hors ligne : 115/154 images déterministes, 7 `ltsProduct` seulement (extension côté Compose). | Quatre reçus du **même déploiement** Compose, FastAPI Cloud/TrueNAS, Site, OWNER : `entityRef`, `catalogRevision`, image/SHA, identité hôte, ACL négatives et rollback. Ne retirer les lecteurs V1 qu'après parité acceptée. Vérifier `/api/homelab/versions` OWNER sur preuves d'image et LTS, sans inventer `none` Renovate. [Contrat](site-architecture-catalog-handoff.md). |
| **H13 · F10 — CTEM/SAST/DAST/crypto** | **Compose** collecte, **FastAPI** projette, **DefectDojo** suit. Code SARIF, projections et correctifs auth/500 fusionnés ; montage privé, scan complet et réimport non reçus. | Deux scans natifs sur SHA/scope autorisés : ZAP/Nuclei/Trivy/Prowler, SARIF OASIS, TLS/SSH/PQC ; réimport DefectDojo avec déduplication et réouverture ; refus OWNER/SERVICE 401/403/429 ; retester ZAP 10023/40018 sur l'image déployée. `SKIPPED` ≠ PASS, finding absent ≠ résolu. [Pilote](h13-sast-pilot.md) · [Recette](runbooks/sast-evidence-rollout.md). |
| **H10 — profils TrueNAS** | **Compose**, non FastAPI. Aperçu OWNER codé ; isolation et reprise non reçues. | Inventaire Apps/VM/crons/ZFS, ressources/dépendances ; `TP-06/TP-07`, rollback, reboot et preuve de non-réactivation d'une App arrêtée. Aucune activation implicite ; conditionne H16 et H04. |
| **H16 — ESO/Talos et Keycloak OIDC** | **Compose** détient secrets/ESO ; **FastAPI** valide identité. Keycloak IdP commun ; device grant/JWKS codés, recette non reçue. | Après H10 : provider ESO existant, RBAC/TLS, canari lecture/rotation/restauration ; `KEYCLOAK_OWNER_SUBJECTS`, PKCE RFC 8628 et refus d'issuer étranger. Pas de nouveau coffre Vault ni retrait prématuré ROPC. [ADR](adr-0001-workstation-identity-broker.md). |
| **H04 — Deception Lab** | **Compose** ; `DECEPTION BLOCKED` tant que H10/isolation non reçus. | Simulation bénigne `HP-01..HP-12`, egress deny-all, absence d'accès datasets/secrets/identités, tests WAF/rollback. Aucune activation ni exposition WAN automatique. HP-07/TP-08 : [add-deception-evidence-projection](../openspec/changes/add-deception-evidence-projection/tasks.md) (projection OWNER, réception NOT_RUN). |
| **H19 — HAOS** | **Compose/HAOS** ; installation historique déjà effectuée, ne pas la rejouer. | Versions OS/Core/Supervisor, sauvegarde neuve restaurée, reboot, App TrueNAS legacy inactive, rollback. |
| **H18 — IoT/inventaire** | **Compose/HAOS**, après H19. | IDs durables NetBox/Scanopy/ntopng, relations hôte→service→appareil ; Flexom/Overkiz avant pilotes USB/radio ; aucune mutation volets/alarme. |

**Dépendances :** H17 reste la première porte globale ; le préflight H05 est nécessaire pour fiabiliser les observations. H13 s'appuie sur ces preuves, H10 conditionne H16 puis H04, et H19 précède H18. Aucun ancien effectif (26, 74, 227) n'est une constante de production.

## P1 — Recettes et mesures transverses non closes

| Item | Résidu et responsable |
| --- | --- |
| **AUD-01 · instantané d'audit TrueNAS (19/12)** | **FastAPI** : `GET /api/audit/snapshot` CODED/TESTED (lecture LAN directe seulement, 404 via tunnel/Traefik/Cloud, projection v1 avec `build_revision`). **Compose** : collecteur `collect-fastapi-audit-snapshot.py`, cron 09:20, montage `ro` `/mnt/cpool/logs/fastapi-audit` CODED/TESTED. Restent après fusion des deux PR : `reconcile-cron-jobs.py --apply`, redéploiement Sample ; preuve `http://172.17.0.24:8091/api/audit/snapshot` → 200 `stale: false`, NOT_RUN. |
| **RUN-01 · Gatus/TrueNAS** | **Compose** : fournir un `appId` Gatus stable. **FastAPI** : recetter en OWNER/UI `Running=True/False/Unknown` et `unmappedNotRunning` introduits par #557 sur une image réelle. Arrêt volontaire ≠ panne ; réception API reçue le 17/12 sur TrueNAS 1.73.1 (`7b4256bc`) en OWNER `X-Diagnostics-Key` depuis le LAN et via MCP : `immich` `Running=False/AppNotRunning`, `notRunning=9`, `unmappedNotRunning=13`, 4 `Unknown/Deploying`. Rendu UI OWNER `NOT_RUN` (connexion Cloudflare Access/Keycloak du propriétaire). |
| **F01/F06 · expérience UI** | **FastAPI** : première visite, retour mobile après veille, cache `pending/stale/scheduled`, perte réseau et reprise ; aucun appel OWNER anonyme. [Recette](runbooks/home-operations-transition.md). |
| **F02/F08 + H14/F07 · performance** | **FastAPI/Compose** : mesures cold/warm/revisit, coût Redis, CPU/RAM/ZFS et métriques Prometheus ; métrique absente ≠ 0 et aucun probe Cloud→LAN. |
| **AISEC-01/02/03** | **FastAPI/Compose** ; pilote existant et suite historique conservés, nouveau canari CODED et bornes renforcées, 16 tests ciblés offline, PR #582 fusionnée. Résidus et preuves : [add-mcp-deception-controls](../openspec/changes/add-mcp-deception-controls/tasks.md) ; H04 BLOCKED pour recette connectée. [Procédure](runbooks/model-security-eval-pilot.md). |
| **H21 · F16 FreshRSS** | **Compose** : cron unique, secret HMAC, fraîcheur et expiration ; **FastAPI** : prompt Langfuse `production`, LiteLLM, publication et GET Cloud `state=published` récents. Aucune activation du Site avant preuve. [Recette](runbooks/freshrss-ai-publication.md). |
| **F15/F17/F18 · intégrations** | **FastAPI/Compose** : scopes GitHub App, MCP/Keycloak, Slack/Apprise, budgets ; tests de refus et absence de secrets dans les logs. |
| **ARCH-01 · raisons des UNKNOWN** | **FastAPI** : `GET /api/site/health/v2` ajoute `reason` (énumération fermée, seulement si `unknown`) ; cycle de vie du label catalogue `albandrieu.com/operational-state` > ambiguïté > preuve périmée > non observé, calculable sur Cloud (catalogue V2 + relais). CODED/TESTED (tests unitaires offline). **Relais horaire** (décision du 20/12) : `WAKE_HOURS` passe à 24 créneaux, soit 24 réveils Cloud par jour au lieu de 4 ; `FRESH_SECONDS` reste à 900 (contrat Site), le TTL reste à 45 000 s ; CODED/TESTED, [impact FinOps](runbooks/fastapi-cloud-runtime-cost-guard.md#relais-horaire-décision-propriétaire-du-2012-f06458). **Site Alban** : afficher la raison sur `/architecture`. DEPLOYED `NOT_RUN`. |
| **PT-01 · pass-triage commun** | **OpenClaw/FastAPI** : prouver parité des reçus H05/H17 et des portes L1/L2/L3 au même SHA avant de remplacer le CLI natif ; aucun accès LAN implicite. |

## P2 — Dette suivie et décisions différées

- **RoutePolicy / ASGI / JWT / MCP** : signatures, issuer/audience, JWKS, WebSocket/A2A et refus avant politique stricte ; aucune ouverture OWNER pour améliorer l'UI.
- **Refactoring** uniquement après profilage ou régression reproductible ; jamais par nombre de lignes seul. **Atlas L3** : reste mypy dans la gate, `tests/integration` en CI avec Postgres/Redis éphémères (preuve : PASSED, pas SKIPPED) et test de contrat `/api/public-topology` partagé avec nabla-compose.
- **H03/H09** (secret/TLS) seulement comme prérequis conditionnel de la porte active.
- **IPv6 Freebox/R7000**, média/VPN et upgrades non indispensables restent différés dans le [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md).

## Responsabilités et clôture

FastAPI maintient API, DTO, UI, comparateur et `RoutePolicy`. Compose maintient TrueNAS, Gatus, certificats, sources et déploiement ; Site Alban consomme V2. Une porte n'est fermée que sur **CODED + TESTED + DEPLOYED + ACCEPTED** (preuves au SHA et au point de vue réel). Toute anomalie nouvelle doit avoir propriétaire, blocage et recette dans la porte existante, sans recopier une liste historique.
