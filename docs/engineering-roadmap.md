# Roadmap active — FastAPI Sample

> Réconciliation au **2026-12-13** · Source de vérité des tâches FastAPI à réceptionner.
> **Décision opérateur validée le 13 décembre 2026.** Ne pas déduire
> `DEPLOYED` ou `ACCEPTED` d'une fusion GitHub. Les anciennes preuves
> demeurent [archivées](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md).

> **Ordre du portefeuille validé le 13/12** :
> **H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18**.
> La passe locale FastAPI commence par le **préflight H05**, puis la recette
> inter-dépôts H17. Ce préflight n'avance pas H05 devant H17 dans
> [le portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md).
> La passe locale H05 reste un préflight et ne décale pas la gate H17.

**Sémantique obligatoire :** `CODED` = code versionné et éventuellement
fusionné ; `TESTED` = tests effectivement exécutés sur SHA précis ;
`DEPLOYED` = image/digest/version observés en environnement réel ;
`ACCEPTED` = test de réception indépendant, daté, réussi.
`NOT_RUN`, `DENIED`, `STALE`, `UNVERIFIED`, `SKIPPED` ne sont pas
des preuves de succès et ne signifient jamais `DOWN`.
Conserver SHA, source, heure UTC, périmètre, réponse attendue/réelle,
et rollback, sans secrets ni findings privés dans Git.

## Décision approuvée — ordre global et portes de sortie

| Rang | Porte de réception et owner | Prochaine preuve / dépendance bloquante | Situation au 13/12 |
| --- | --- | --- | --- |
| **1 · H17** | Catalogue Backstage V2 : **Compose** émet, **FastAPI** projette, **Site Alban** consomme. | Quatre reçus comparables du **même déploiement** (Compose, FastAPI Cloud/TrueNAS, Site Alban, OWNER), avec `entityRef`, `catalogRevision`, SHA/image, ressource hôte, refus anonyme et rollback ; auditer les lecteurs avant suppression V1. Inventaire versions déclarées/observées, LTS maintenues et upgrades manquants, PR Renovate sur preuve d'image, couverture par entityRef. | Contrats V2 et garde `#501` **CODED** ; intégration sur versions servies **ACCEPTED NOT_RUN**. Pas de retrait V1 autorisé. |
| **2 · H05** | Qualité des observations Cloud ↔ TrueNAS : **FastAPI** + **Compose**. | À version Cloud compatible `inactive` **déployée et vérifiée**, activer le drapeau TrueNAS via Compose, comparer deux vues publiques de même révision, fraîcheur et portée après veille ; expliquer tous les écarts et relier Gatus/Prometheus aux sources. | Correctifs `#529` et `#532` **fusionnés** ; activation flag et recette de parité **NOT_RUN**. Préflight FastAPI local autorisé avant H17. |
| **3 · H13** | CTEM, SAST/DAST, crypto : **Compose** produit, **FastAPI** projette, **DefectDojo** suit les findings. | Deux scans natifs complets et SARIF OASIS validés, pin de révision/catégorie indépendante, reimport réellement traité (déduplication/réouverture), ACL OWNER/SERVICE négatives, ZAP/Nuclei/Trivy/Prowler, preuves SSH/TLS/PQC. | Projections et préflight `#518/#520/#521/#526/#527` et pilotes Compose `#559/#580` **CODED** ; réception et montages `NOT_RUN`. |
| **4 · H10** | Profils TrueNAS et capacité : **Compose** maître du contrôle, **FastAPI** aperçu OWNER. | Inventaire Apps/VM/crons/ZFS, ressources, reprise, garde `TP-06/TP-07`, rollback et preuve qu'une App désactivée ne se réactive pas ; pas d'activation implicite. | Preview `CODED/TESTED` hors ligne historique ; sécurité et runtime `NOT_RUN`. Débloque H04. |
| **5 · H16** | ESO/Talos et Keycloak OIDC : **Compose** possède le déploiement, FastAPI observe. | Après H10 : provider existant authentifié, SecretStore borné, RBAC/TLS/rotation, refus et restauration. Keycloak reste IdP. Pas de HashiCorp Vault/OpenBao. | ESO cible approuvée, déploiement/recette NOT_RUN. Vaultwarden conservé ; ESO ne stocke pas les secrets. |
| **6 · H04** | Isolation / Deception Lab : **Compose** avec vues assainies FastAPI. | Après H10 : tests `HP-01..HP-12`, egress deny-all, absence d'accès aux secrets/datasets privés, firewall/WAF et reprise ; simulation bénigne uniquement. | `DECEPTION` **BLOCKED** jusqu'aux preuves indépendantes. Part code FastAPI **CODED/TESTED** hors ligne (refus du profil `deception` et des drapeaux forgés) ; `HP-01..HP-12`, egress et reprise `NOT_RUN` ([passe du 14/12](runbooks/2026-12-14-openclaw-roadmap-pass.md)). |
| **7 · H19** | HAOS : **Compose** / Home Assistant. | Version OS/Core/Supervisor réelle, sauvegarde neuve restaurée, reboot, App TrueNAS legacy non réactivée, rollback. | HAOS déployé historiquement selon Compose, recette finale `NOT_VERIFIED` ; ne pas refaire l'installation. |
| **8 · H18** | IoT et inventaire : **Compose/HAOS**, NetBox/Scanopy/ntopng, catalogue V2. | Après H19 : IDs durables et relations hôte→service→appareil ; Flexom/Overkiz avant pilotes USB/radio ; aucune mutation volets/alarme/achat non approuvé. | Inventaire et intégrations à réceptionner ; étape finale des chantiers actifs. |

**Exceptions sans modification de cet ordre** : toute correction réversible
d'une faille exploitable, panne CI bloquante ou perte de preuve critique peut
être traitée immédiatement ; **H03/H09** (secrets/TLS) se
déclenchent uniquement comme prérequis. **H11/H21** (factory/GPU, FreshRSS)
continuent en maintenance ou tests non intrusifs sans ouvrir une nouvelle gate.
**IPv6 Freebox/R7000, média/VPN et upgrades non indispensables** restent
différés. La décision est reportée dans le portefeuille Compose #593, sans nouvelle worklist autonome.

## P0 — Prochaines actions exécutables dans FastAPI

| File / livrable | Code et blocage réel | Preuve minimale d'acceptation |
| --- | --- | --- |
| **H05 · F03/F09 — 1er préflight FastAPI** | `#529/#532` fusionnées : filtre `inactive` par relais signé ; émission désactivée par défaut ; vieillissement invalides/fractionnaires fail-closed. **Owner Compose** : version Cloud et drapeau TrueNAS ; **Owner FastAPI** : CI au SHA et comparer deux instances. | `pytest` relay/UI/comparateur, gates L2/L3, puis preuve Cloud **avant** activation TrueNAS ; `/api/ui/services` deux côtés, `boardState/catalogRevision`, effectifs cinq états, sources/âges réels, sommeil/réveil et refus correctement étiquetés. Le chiffre historique de 26 services est un **objectif à revérifier**, pas une constante de production. [Runbook](runbooks/cloud-probe-evidence-coverage.md). |
| **H17 · F11 — réception V2 inter-dépôts** | FastAPI `site_health_v2` et garde révision `#501` déjà codés. **Bloqueur** : quatre reçus de Compose/Site/OWNER, inventaire des lecteurs legacy, identité des ressources/VM/Talos. [Passe datée](runbooks/2026-12-13-openclaw-roadmap-pass.md). | Rapprocher `entityRef` et `catalogRevision` identiques avec l'image active et les cartes Site ; tester révision divergente et refus anonyme. Maintenir V1 tant que la migration consommateur n'est pas acceptée. Réutiliser `/api/homelab/versions` OWNER : comparer version déclarée et observée à la cible LTS, distinguer mise à niveau catalogue et déploiement ; métadonnées producteur Compose et couverture Talos/VM à recevoir, pas d'upgrade automatique. |
| **H13 · F04/F10 — sécurité avant activation** | Les modules SAST/crypto, lecteur privé commun et reçus DefectDojo sont codés, non déployés prouvés. **Compose** : permissions UID/0600, montage RO et publication atomique ; **FastAPI** : tests HTTP OWNER/SERVICE et détection de fuite ; **DefectDojo** : preuves d'import et réouverture. | Preuves natives SARIF/DefectDojo indépendantes + scans ZAP/Nuclei/Trivy/Prowler sur SHA et scope autorisés ; `absent` ≠ résolu, `SKIPPED` ≠ PASS, aucune fermeture automatique. [Contrat](h13-sast-pilot.md) · [runbook](runbooks/sast-evidence-rollout.md). |
| **F01/F06 — UI et retour après veille** | Performance et instantanés `#481` codés ; réception navigateur mobile/production **NOT_RUN**. | Première visite, retour après plusieurs heures, perte réseau/revalidation, états `pending/stale/scheduled`, cache conservé, pas de `DOWN` ni de `OK` fabriqué, aucun appel OWNER anonyme. [Recette](runbooks/home-operations-transition.md). |
| **F04 — qualité de `master` / contrôles de sécurité** | `#355` traite le suivi CI ; #537 : `pwdlib`, `AsyncSession` fastapi-users, `/profile-me` et `/test/*` réservés au dev ; ZAP 10023 TrueNAS 1.69.3 (run 49160898722) : 2 instances ; `/events` (500 systématique, canal Redis inversé) et pannes Redis en 503 corrigés ici ; ZAP TrueNAS 1.70.0 (run 49179665231, logs du conteneur) : 500 aussi sur `/notes/add` (octet NUL refusé par PostgreSQL) et `/auth/register` (`name` NOT NULL ignoré par `UserCreate`), désormais 422 ; `/keycloak/login` en 502 Cloudflare pendant le redémarrage TrueNAS (transitoire, hors code). Une PR fusionnée n'est pas une preuve de CI verte actuelle. | Vérifier les contrôles requis sur la tête réelle de `master`, et les deux exécutions post-fusion exigées ; tests négatifs des routes ; corriger sans bypass WAF ni exception d'auth. [Master red](../scripts/ci/master_red_issue.py). |
| **H21 · F16 — RSS/LLM (entretien conditionnel)** | FreshRSS → Langfuse → LiteLLM → HMAC Cloud : un article publié le 30/11, preuve actuelle de fraîcheur **NOT_RUN** ; cron ne couvre pas dimanche et TTL 24h. **Owner Compose** pour cron/clé ; FastAPI pour collecte/projection. | Contrôler prompt `production`, classification bornée, publication `state=published` et GET Cloud avec items récents ; vérifier auth, expirations et aucun double cron. N'activer Site Alban qu'après acceptation. [Runbook](runbooks/freshrss-ai-publication.md). |

**Constats locaux reçus le 13/12 — réception partielle, non vérifiée
indépendamment** : H05 : Cloud/TrueNAS **1.67.0**, relais actif,
`SEND_INACTIVE` OFF et **74 écarts** Cloud uniquement ; attendre board
`fresh`, envoi HMAC observé, révision/TTL et rollback avant approbation
d'activation. H17 : révision concordante, Site Alban **227 entités**,
refus anonymes 401 ; **3 consommateurs V1 signalés mais non localisés**.
Le test Site S0 interdit déjà les lecteurs catalogue V1 : demander chemins,
routes et SHA avant de migrer, et préserver les routes anciennes jusque-là.
H13 : SAST OFF et montage absent, **NOT_RUN**, owner Compose. CI : un
échec L2 local `test_model_eval_use_cases` dépend du clone/venv sans cause
établie ; ne pas désactiver la sandbox. [Détails datés](archive/2026-12-13-fastapi-p1-and-h05-h17-h13-evidence.md).

**Prochaine passe sans modification runtime** : vérifier les tests sur la tête
Git de la branche, collecter la liste des checks *requis*, préparer les
quatre reçus H17 et un paquet de comparaison H05. Les travaux H13/H10
peuvent préparer des fixtures et runbooks **hors ligne**, mais n'avancent
pas la gate sans les preuves amont.

## P1 — Fiabilité, sécurité et budget

Les travaux P1 restent conditionnés par les portes P0. Les constats datés et
les réceptions détaillées sont [archivés](archive/2026-12-13-fastapi-p1-and-h05-h17-h13-evidence.md) ;
les procédures de recette restent dans les runbooks liés.

| ID / propriétaire | Action encore utile et preuve exigée |
| --- | --- |
| **F02/F08** · FastAPI | Mesurer cold/warm/revisit, coût Redis, RAM/I/O et phases de démarrage avant optimisation ; aucun probe Cloud→LAN. |
| **H14/F07** · FastAPI/Compose | Réconcilier CPU/RAM/ZFS, Prometheus et hôte→service ; métrique absente ≠ 0. |
| **F05/F12/F13/F14** · Compose | Recevoir ACL, Freebox/Cloudflare, DNS ; IPv6 différé. |
| **H13/F10/F10b** · FastAPI/Compose | Corréler ZAP/Nuclei/Trivy/Prowler, SARIF et DefectDojo ; tester auth Tavily/notes, refus 401/403/429, aucune fuite. [Pilote](h13-sast-pilot.md). |
| **AISEC-01/02/03** · FastAPI/Compose | Mesurer deux paires base/variante sur six cas juridiques synthétiques, puis ACL/guardrails. Consentement cloud explicite, scores, traces, budget/tokens, refus 429 et SHA ; aucun brut dans Git. [Résultats](model-evaluation-results.md) · [Runbook](runbooks/model-security-eval-pilot.md). |
| **H16** · FastAPI/Compose | Valider Keycloak/Entra device grant RFC 8628, JWKS et refus d'issuer étranger avant retrait ROPC. Owner Keycloak `CODED` (#538/#539, client `fastapi-sample` du realm `nabla`, Compose #601) ; reste `KEYCLOAK_OWNER_SUBJECTS` et réception PKCE. [ADR](adr-0001-workstation-identity-broker.md). |
| **Inventaire/H17** · Compose/FastAPI | Relier NetBox/Scanopy/ntopng et `entityRef`/ressource physique ; absence ≠ relation inventée. |
| **RUN-01** · FastAPI/Compose | PR #557 : `Running` distingue `True`/`False`/`Unknown` des états App, conteneur lié manquant et instantanés périmés ; seul `ComposeProfileStopped` est exclu de `notRunning` (une panne de conteneur lancé reste comptée). **CODED**, réception du HEAD en CI puis relevé TrueNAS **NOT_RUN**. **Owner Compose** : identité `appId` explicite de Gatus ; **Owner FastAPI** : recette de consommation Gatus/UI et preuve `/api/homelab/status` sur image déployée. Ne pas convertir `in_sync` en `healthy` ni `Unknown` en `DOWN`. |
| **F15/F17/F18** · FastAPI/Compose | Vérifier scopes GitHub App, Slack/Apprise, MCP et budgets ; aucun secret dans les logs. |

**SAST-01/REUSE-01** : PR #526/#527 fusionnées (code `CODED`) ;
montage privé RO/UID/0600, ACL OWNER/SERVICE, réimport DefectDojo et
preuves SAST/crypto `DEPLOYED/ACCEPTED NOT_RUN`.
[Contrat](h13-sast-pilot.md) · [OSS](security/open-source-reuse-map.md).

## P2 — Architecture et dette résiduelle

- **RoutePolicy / ASGI / JWT / MCP** : couvrir signature, issuer, audience, JWKS indisponible, WebSocket/A2A et refus avant activation stricte ; aucune ouverture OWNER pour corriger l'UI.
- **Refactoring ciblé** : `home-operations.js`, `home-operations-model.js` et diagnostics API ; extractions uniquement après mesure ou régression reproductible, pas par métrique arbitraire de lignes. #523 : handlers `users` sync ; `get_user_db` doit encore fournir une vraie session async à fastapi-users.
- **PT-01 — CODED** : extension H05/H17 `scripts/agent_plugins/fastapi_roadmap.py`, [moteur et pilote opt-in](../AGENTS.md), [décision factory OpenClaw #58](https://github.com/AlbanAndrieu/nabla-openclaw/pull/58). Parité réelle `NOT_RUN` ; CLI natif conservé ; aucune exécution autonome avant parité, ni accès LAN ou secret implicite.
- **IPv6 Netgear/Freebox** : différé par décision opérateur. La planification appartient à la [roadmap Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap.md).


### H04 / H13 — VM sandbox, crypto, export

VM PLANIFIÉ `NOT_RUN` ; Talos/GPU DIFFÉRÉ (Compose) ; CRYPTO-01 : inventaire H13, TLS sortant vérifié, agrégats OWNER CRYPTO-02 projetés en lecture seule depuis [Compose #544](https://github.com/AlbanAndrieu/nabla-compose/pull/544) ; montage privé dédié et recette UI/403 encore NOT_RUN, runtime/FIPS `NOT_RUN` ; export TESTED : [runbook](runbooks/sandbox-crypto-export-pilot.md).

## Livraison et responsabilités

Pour clore un item, associer **SHA du code, image déployée, environnement, date, point de vue de la sonde, résultat attendu/réel**. `CODED` ≠ `ACCEPTED`. Ne pas clôturer un point seulement sur les anciens chiffres d'un dashboard. L'ordre des travaux homelab inter-dépôts dépend du [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md).

- **FastAPI** : API, projections, tests, lecture publique assainie et OWNER.
- **Compose / TrueNAS** : sources, secrets, déploiement, DNS/Access, Prometheus, actifs physiques.
- **Site Alban** : consommateur catalogue/health/RSS et rendu.
- **Dossiers de preuves** : [runbooks](README.md), [incidents](incidents.md), [backlog historique](engineering-backlog.md) (archive, pas seconde roadmap).

## Décisions terminées — ne pas rouvrir sans régression

La météo racine est déplacée à `/demo/sensors` ; catalogue V2 et séparation public/OWNER sont codés, non acceptés en production. pfSense n'est plus l'edge ; distinguer échec de sonde, refus Cloudflare et observation historique. Les anciennes validations restent dans l'[historique immuable](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md).
