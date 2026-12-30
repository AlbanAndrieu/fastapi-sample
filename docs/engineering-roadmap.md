# Roadmap active — FastAPI Sample

> Réconciliation au **2026-12-29** · Source de vérité des tâches FastAPI à réceptionner.
> Ordre validé le 13/12 : **H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18**.
> Préflight H05 accepté le 18/12 ; catalogue V2 accepté par le propriétaire le 23/12. Priorité aux reçus résiduels H17/H05, puis H13 ; conserver l'ordre du [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md).

## Règles de réception et nettoyage

**Traçabilité OpenSpec :** [index des chantiers actifs](../openspec/README.md). Les exigences et tâches non closes résident dans les changements associés ; la roadmap conserve priorités, preuves, dépendances et états de réception.

`CODED` = code versionné ; `TESTED` = tests réussis au SHA ; `DEPLOYED` = image/digest effectivement observés ; `ACCEPTED` = recette indépendante, datée et réussie. Fusion Git, CI verte, `STALE`, `DENIED`, `SKIPPED` et `NOT_RUN` ne sont pas interchangeables. Pas de `DOWN` ou `OK` inféré d'une sonde absente. La preuve inclut heure UTC, environnement, SHA/image, `entityRef`, `catalogRevision`, provenance, résultat attendu/réel et rollback.

**Suppression du backlog actif :** ne pas rouvrir les changements de code déjà fusionnés. Les tests de réception manquants demeurent sous leur porte Hxx ; [Archive de référence](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md) · [Détails 13/12](archive/2026-12-13-fastapi-p1-and-h05-h17-h13-evidence.md) · [Backlog archivé](engineering-backlog.md). [Historique complet au 25/12 avant consolidation](https://github.com/AlbanAndrieu/fastapi-sample/blob/6be3ee126a54f274dfdf50e874fe5ce23dee960c/docs/engineering-roadmap.md).

## Acquis du 22 au 24/12/2026

Code #658 `bdeac5f`, release 1.96.0 `9d72bc5` : [CI historique verte](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/51619665610), sans preuve du HEAD actuel ni de l'image servie. Master ultérieur `51644291085` rouge (pytest et politique ZAP TrueNAS). H13, H05/UI, HP-07 API, H21, PT-01 et WEBMCP restent acquis ; références dans l'historique Git ci-dessus, ne pas les rejouer.

## Exécution autonome hors homelab — décision du 24/12

Deux files, sans modifier l'ordre des portes de réception :

- **Maintenance** : incident CI/master ou PR rouge. Une correction de test, de formatage ou de doc ne vaut pas livraison fonctionnelle ; aucune nouvelle fiche de recette. Ne pas convertir une PR Ready en Draft par automatisme.
- **Livraison** : tâche OpenSpec `[CODE]` libre, même indentée ; ensuite amélioration mesurée ou aucun changement. Prochaines : HP-07 UI OWNER 1.3a, benchmark DAST hors ligne 1.2a. Une passe dédiée peut préparer sa Draft isolée même si master est rouge, sans déclarer master vert ni fusionner. Tests et protections inchangés.
- **Réception différée** : H17/H05/H13/H10/H16/H04/H19/H18 et autres recettes LAN/SSH/OWNER restent NOT_RUN dans leurs tâches OpenSpec. Aucun retry, demande opérateur, copie de fiche ou accès présumé.

PT-01 : le CLI natif #660 distingue les files, propose un prochain item indépendant après une PR verte, réserve du temps pour les gates/rapport et expose un reçu de passe (tâche réellement fermée avec code/test et L1 au SHA, modèle et skills déclarés ou inconnus). L'intégration et le scheduler OpenClaw restent à recevoir (NOT_RUN) ; aucun déploiement. [Tâches PT-01](../openspec/changes/verify-integrations-agent-parity-p1/tasks.md).

## P0 — Portes ouvertes, en ordre d'exécution local

| File / livrable | Propriétaire, blocage vérifié | Prochaine preuve de sortie |
| --- | --- | --- |
| **H05 · F03/F09 — préflight FastAPI** | **ACCEPTED** | **Accepté par le propriétaire le 18/12** sur la mesure de fidélité 109/109 du 16/12 (écarts restants = bascules TrueNAS expliquées et corrigées par #568), sans nouvelle double vue `fresh`. Résiduels (propriétaire FastAPI) : 24/12, lots relayés vide (02:00 UTC) puis partiel (04:00) : gardes CODED/TESTED, cause TrueNAS à lire ([tâches](../openspec/changes/close-relay-residuals-h05/tasks.md)). [Recette](runbooks/cloud-probe-evidence-coverage.md). Nouvelle spécification [relay WAN inverse](../openspec/changes/add-cloud-external-status-relay/proposal.md), consommateur, watermark signé Redis et projection OWNER CODED le 26/12 ; test Python CI et réception Compose (AOF durable, clés, egress, image/SHA) NOT_RUN, activation OWNER différée. |
| **H17 · F11 — réception V2 inter-dépôts (priorité globale 1)** | Compose produit, FastAPI projette, Site consomme. Catalogue V2 **accepté le 23/12** ; DTO, révision, versions/LTS/Renovate CODED/TESTED. Renovate : images citées/alias Docker Hub corrigés (29/12, 28 tests PASS). Aucun lecteur V1 FastAPI (17/12). Cloud/TrueNAS 1.76.2 et révisions identiques 19/12 ; ACL 401 ([preuves](site-architecture-catalog-handoff.md)). | Reçu résiduel OWNER versions Cloud ≥ 1.80.0 (#591), image/digest/rollback et mêmes `entityRef` / `catalogRevision` sur les quatre vues. Ne pas inventer `none` Renovate. [Tâches](../openspec/changes/receive-catalog-v2-h17/tasks.md). |
| **H13 · F10 — CTEM/SAST/DAST/crypto** | Compose collecte, FastAPI projette, DefectDojo suit ; SARIF et refus CODED/TESTED. ZAP réellement vert le 24/12 puis master rouge `51644291085` ; 40018 : faux positif démontré le 28/12 (tâche 1.3j). | Reçus image/SHA, ZAP règle/route/code HTTP, deux cycles SARIF/DefectDojo avec réimport/dédoublonnage, Nuclei/Trivy/Prowler, TLS/SSH/PQC et ACL négatives. 37 tests hors ligne PASS rapportés le 25/12 ; LAN/OWNER NOT_RUN. [Tâches](../openspec/changes/receive-ctem-crypto-h13/tasks.md) · [pilote](h13-sast-pilot.md) · [recette](runbooks/sast-evidence-rollout.md). |
| **H10 — profils TrueNAS** | **Compose**, non FastAPI. Aperçu OWNER codé ; isolation et reprise non reçues. | Inventaire Apps/VM/crons/ZFS, ressources/dépendances ; `TP-06/TP-07`, rollback, reboot et preuve de non-réactivation d'une App arrêtée. Aucune activation implicite ; conditionne H16 et H04. |
| **H16 — ESO/Talos et Keycloak OIDC** | Compose ESO/secrets, FastAPI identité. IdP commun, device grant/JWKS et projection Kubernetes CODED/TESTED. | Après H10 : provider ESO existant, RBAC/TLS, canari lecture/rotation/restauration ; OWNER, PKCE et refus d'issuer étranger. Pas de nouveau Vault ni retrait prématuré ROPC. Compose : déclarer provider Kubernetes après déploiement. [ADR](adr-0001-workstation-identity-broker.md). |
| **H04 — Deception Lab** | **Compose** ; `DECEPTION BLOCKED` tant que H10/isolation non reçus. | Simulation bénigne `HP-01..HP-12`, egress deny-all, absence d'accès datasets/secrets/identités, tests WAF/rollback. Aucune activation ni exposition WAN automatique. HP-07 : contrat [Compose #766](https://github.com/AlbanAndrieu/nabla-compose/pull/766) et route OWNER FastAPI #655 CODED/TESTED ; UI OWNER à coder puis recette privée NOT_RUN. TP-08 attend le contrat séparé isolation/ressources/rollback (Compose). [Tâches](../openspec/changes/add-deception-evidence-projection/tasks.md). |
| **H19 — HAOS** | **Compose/HAOS** ; installation historique déjà effectuée, ne pas la rejouer. | Versions OS/Core/Supervisor, sauvegarde neuve restaurée, reboot, App TrueNAS legacy inactive, rollback. |
| **H18 — IoT/inventaire** | **Compose/HAOS**, après H19. | IDs durables NetBox/Scanopy/ntopng, relations hôte→service→appareil ; Flexom/Overkiz avant pilotes USB/radio ; aucune mutation volets/alarme. |

**Dépendances :** H17 reste la première porte globale ; le préflight H05 est nécessaire pour fiabiliser les observations. H13 s'appuie sur ces preuves, H10 conditionne H16 puis H04, et H19 précède H18. Aucun ancien effectif (26, 74, 227) n'est une constante de production.

## P1 — Recettes et mesures transverses non closes

| Item | Résidu et responsable |
| --- | --- |
| **AUD-01 · instantané d'audit TrueNAS** | FastAPI : `GET /api/audit/snapshot` CODED/TESTED (LAN seul, 404 tunnel/Cloud, `build_revision`). Compose : collecteur/cron 09:20, montage RO CODED/TESTED. Reçu 200 `stale: false` sur image attestée NOT_RUN. |
| **RUN-01 · Gatus/TrueNAS** | Compose : `appId` Gatus stable. FastAPI : API OWNER 1.73.1 reçue le 17/12 (immich arrêté, 9 notRunning, 13 unmapped, 4 Unknown/Deploying). UI OWNER et image récente NOT_RUN ; arrêt volontaire ≠ panne. |
| **F01/F06 · expérience UI** | **FastAPI** : recette anonyme 24/24 sur Cloud 1.95.0 (24/12 11:05 UTC, assets déployés), reprise réseau et expiration corrigées. Restent TrueNAS, veille d'un vrai téléphone, Firefox/Safari et UI OWNER. [Tâches](../openspec/changes/verify-ui-runtime-observability-p1/tasks.md). |
| **F02/F08 + H14/F07 · performance** | Cache assets Cloud 1.94.x : retour API 884 → 156 ms (1 mesure), 26/26 assets repris. #656 : fallback catalogue 7,9 → 2,9 ms CPU hors ligne. #658 : Gatus, job/scheduled testés. Restent Redis, CPU/RAM/ZFS, Prometheus et TrueNAS ; aucun probe Cloud→LAN. [Tâches](../openspec/changes/verify-ui-runtime-observability-p1/tasks.md). |
| **AISEC-01/02/03** | **FastAPI/Compose** ; pilote existant et suite historique conservés, canari borné (#582) et adaptateur MCP (#650) lié à une identité Keycloak de rôle `ai-lab`, CODED/TESTED (23/12), désactivé. Résidus et preuves : [add-mcp-deception-controls](../openspec/changes/add-mcp-deception-controls/tasks.md) ; H04 BLOCKED pour recette connectée. [Procédure](runbooks/model-security-eval-pilot.md). |
| **H21 · F16 FreshRSS** | **Compose** : cron unique, secret HMAC, fraîcheur et expiration ; **FastAPI** : prompt Langfuse `production`, LiteLLM, publication. Site : activation décidée le 23/12 ; Cloud reçu le 24/12 ; cron dimanche corrigé et fusionné dans [Compose #781](https://github.com/AlbanAndrieu/nabla-compose/pull/781), déploiement du cron et preuve dimanche NOT_RUN ; Vercel NOT_RUN. [Tâches](../openspec/changes/verify-freshrss-publishing-h21/tasks.md). [Recette](runbooks/freshrss-ai-publication.md). |
| **F15/F17/F18 · intégrations** | **FastAPI/Compose** : scopes GitHub App, MCP/Keycloak, Slack/Apprise, budgets ; tests de refus et absence de secrets dans les logs. |
| **ARCH-01 · raisons des UNKNOWN** | FastAPI : `/api/site/health/v2` raison énumérée, priorité label catalogue/ambiguïté/preuve périmée/non observé. Relais 24 réveils/jour, fraîcheur 900 s, TTL 45 000 s CODED/TESTED. [FinOps](runbooks/fastapi-cloud-runtime-cost-guard.md#relais-horaire-décision-propriétaire-du-2012-f06458). Site : afficher sur /architecture ; DEPLOYED NOT_RUN. |
| **PT-01 · pass-triage commun** | **OpenClaw/FastAPI** : #645 et OpenClaw #139 fusionnées, parité hermétique 8/8 rapportée côté OpenClaw ; réservations anti-doublon et sélection `[CODE]` codées. Installation workstation, reçu réel même SHA des deux moteurs, L2/L3 et PR d'une passe planifiée NOT_RUN. Pas de remplacement CLI natif avant réception ; aucun accès LAN implicite. |

## P2 — Dette suivie et décisions différées

- **RoutePolicy / ASGI / JWT / MCP** : refus fermés avant politique stricte, aucune ouverture OWNER. Correctifs unicode/issuer/JWKS CODED/TESTED ; Cloud 1.95.0 43/43 refus (24/12, 34 × 401, 9 × 503), MCP/Access non exercés ; TrueNAS NOT_RUN. [Tâches](../openspec/changes/harden-routepolicy-ci-p2/tasks.md).
- **Refactoring** uniquement après profilage ou régression reproductible ; jamais par nombre de lignes seul. **Atlas L3** : mypy à 0 et dans la gate (22/12, TESTED) ; clients MCP/Unleash réparés, runtime NOT_RUN (tâche 1.2d). Restent jobs « PostgreSQL/Redis integration » en contrôles requis (ruleset, propriétaire) et règles `deny` versionnées pour Codex. OpenCode local retiré par #641 (configuration globale seulement).
- **Page opérateur · TLS/SSH** : Compose doit déclarer le lien DefectDojo au catalogue V2 ; scan SSH LAN sans run publié. Relais détaillé #597 CODED/TESTED ; réception Cloud/TrueNAS avec détail activé NOT_RUN ([recette](runbooks/cloud-probe-evidence-coverage.md)).
- **WEBMCP-01 · outils WebMCP publics** : 2 outils lecture seule `/api/ui/services` et `/v2/version` reçus sur Cloud 1.93.0 (API injectée). Origin trial natif et TrueNAS NOT_RUN. [Tâches](../openspec/changes/add-webmcp-public-tools/tasks.md). Aucune donnée OWNER/SERVICE.
- **Dependabot sans correctif amont** (30/12) : pillow ≤ 13.0.0 (pytesseract ; `ImageMath` non utilisé), `npm` embarqué par `@semantic-release/npm` (tar 7.5, glob 13, minimatch 10, promzard, postcss-selector-parser 7.1.6 ; même npm 12). tar racine : override `^8.2.3`. Rejeter une alerte est une décision du propriétaire ; preuve : liste Dependabot vide hors ces cas.
- **CI-01 (22/12)** : auto-merge Dependabot par app de release pour déclencher master, npm lock sync sur PR npm, MCP LAN non annoncé sans clé Cloud : CODED/TESTED. Prochain run push master après fusion Dependabot NOT_RUN.
- **H03/H09** (secret/TLS) seulement comme prérequis conditionnel de la porte active.
- **IPv6 Freebox/R7000**, média/VPN et upgrades non indispensables restent différés dans le [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md).

## Responsabilités et clôture

FastAPI maintient API, DTO, UI, comparateur et `RoutePolicy`. Compose maintient TrueNAS, Gatus, certificats, sources et déploiement ; Site Alban consomme V2. Une porte n'est fermée que sur **CODED + TESTED + DEPLOYED + ACCEPTED** (preuves au SHA et au point de vue réel). Toute anomalie nouvelle doit avoir propriétaire, blocage et recette dans la porte existante, sans recopier une liste historique.

## DAST — profils externe et interne (29/12/2026)

H13 : [contrat des profils DAST](../openspec/changes/add-dast-scan-profiles/tasks.md). ZAP interne isolé et détection de couverture limitée CODED/TESTED hors ligne ; WAF inchangé, worker et réception NOT_RUN. Ordre global inchangé.

## DAST agentique — décision du 20/12/2026

DAST-01/04/05 : [tâches OpenSpec](../openspec/changes/add-agentic-dast-orchestration/tasks.md). Lecture privée Strix SARIF natif CODED ; dépend du worker DAST-02 et du relais pentest/gpt-5.6 DAST-03. Validation du scope, import DefectDojo et runtime NOT_RUN (propriétaire FastAPI). Extension H13/AISEC, PentAGI conditionné à H10/H04; ordre global inchangé. Ne pas rejouer les acquis ni dupliquer les tâches existantes. Strix prioritaire, ZAP/Nuclei conservés. Référence transverse : [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md).

**Strix vuln-0001 (CWE-306, 20/12)** : routes LLM/recherche et appels sortants protégés, inventaire réel des routes avec test bloquant, correctifs #602 et suivants CODED/TESTED. OpenAPI reste REVIEW (strict fermerait ZAP anonyme) ; aucune baisse des contrôles. Retest Strix, Open WebUI avec clé diagnostique et déploiement Cloud/TrueNAS NOT_RUN. Classification détaillée et preuves dans l'historique Git du 25/12 ci-dessus.

## CB-01/05/07 — Nabla CyberBench (27/12/2026)

P0 : qualification synthétique des modèles cyber ; P1 : enrichissement CTEM et agrégats Atlas ; P2/P3 : assistant SOC et étude XDR. [OpenSpec — seul backlog détaillé](../openspec/changes/add-cyberbench/tasks.md). Corpus P0 1.1 et matrice partielle 1.2 CODED/TESTED hors ligne (28/12) : 120 cas + 8 de mise au point, oracles et lock SHA-256 séparés, 21 tests ciblés ; 8/360 cellules, refus et répétitions simulés. Prochaine tâche 1.2 : branchement au runner et preuves de transport/actions ; contrat 1.3, revue indépendante des labels et mesures runtime NOT_RUN. Maintenance du 28/12 : historique condensé, complexité Ruff corrigée sans changer le score ; oracles reformatés sans changement sémantique, empreintes ré-ancrées. Ordre H17/H05/H13/H10/H16/H04 préservé. Le pilote AISEC juridique et les canaris MCP ne sont pas rejoués. Dépendances et responsabilités transverses : portefeuille Compose, Workstation (capacité), Site (projection publique), OpenClaw (propositions sans effet).
