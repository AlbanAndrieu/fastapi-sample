# Roadmap active — FastAPI Sample

> **Décision opérateur validée le 13 décembre 2026.**
> Source de vérité des tâches FastAPI encore à réceptionner. Ne pas déduire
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
| **6 · H04** | Isolation / Deception Lab : **Compose** avec vues assainies FastAPI. | Après H10 : tests `HP-01..HP-12`, egress deny-all, absence d'accès aux secrets/datasets privés, firewall/WAF et reprise ; simulation bénigne uniquement. | `DECEPTION` **BLOCKED** jusqu'aux preuves indépendantes. |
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
| **F04 — qualité de `master` / contrôles de sécurité** | `#355` traite le suivi CI ; les correctifs DAST/Trivy et les problèmes `passlib`×`bcrypt`, auth et notes restent à qualifier. Une PR fusionnée n'est pas une preuve de CI verte actuelle. | Vérifier les contrôles requis sur la tête réelle de `master`, et les deux exécutions post-fusion exigées ; tests négatifs des routes ; corriger sans bypass WAF ni exception d'auth. [Master red](../scripts/ci/master_red_issue.py). |
| **H21 · F16 — RSS/LLM (entretien conditionnel)** | FreshRSS → Langfuse → LiteLLM → HMAC Cloud : un article publié le 30/11, preuve actuelle de fraîcheur **NOT_RUN** ; cron ne couvre pas dimanche et TTL 24h. **Owner Compose** pour cron/clé ; FastAPI pour collecte/projection. | Contrôler prompt `production`, classification bornée, publication `state=published` et GET Cloud avec items récents ; vérifier auth, expirations et aucun double cron. N'activer Site Alban qu'après acceptation. [Runbook](runbooks/freshrss-ai-publication.md). |

**Constats du diagnostic local expurgé du 13/12 (preuves natives
conservées hors Git, non revérifiées ici)** :

- **H05 · PARTIAL / NOT_ACCEPTED** : Cloud et TrueNAS annoncent **1.67.0**,
  avec #529/#532 présents ; relais activé et émission `inactive` encore OFF.
  Le comparateur donne **74 lignes Cloud uniquement**. Cela ne prouve pas
  qu'elles disparaîtront toutes après activation : il manque un board
  TrueNAS `fresh` avec des observations utiles et un envoi HMAC accepté
  effectivement constaté (révision et TTL concordants). L'endpoint public
  ne fournit pas `probe_cache` par contrat : conserver une attestation
  OWNER distincte, sans exposer de provenance privée.
- **H17 · PARTIAL / NOT_ACCEPTED** : `catalogRevision` identique selon les
  quatre surfaces comparées ; Site Alban déclare 227 entités et les
  refus anonymes 401 sont observés. **Trois modules Site Alban** utilisent
  encore V1 : **owner Site Alban** pour inventorier, migrer et tester les
  trois consommateurs. Ne supprimer aucune route V1 avant recette,
  parité V2 et possibilité de retour arrière.
- **H13 · NOT_RUN** : SAST désactivé et preuve privée non montée dans le
  conteneur. **Owner Compose** : préparer le montage RO/UID/0600,
  sans activer de scanner ou import ; **owner FastAPI** : tests ACL,
  lecture fail-closed et validation de la preuve une fois disponible.
- **F04 / CI · BLOCKED** : sur le clone de l'agent, L2 échoue sur
  `tests/test_model_eval_use_cases.py` alors que le test passe sur le
  venv du checkout principal. **Cause non établie** ; comparer
  `sys.executable`/`sys.prefix`, dépendances et `bwrap`/sandbox
  dans les deux environnements, sans contournement ni modification
  du test avant reproductibilité. **Owner FastAPI**.
  Un échec Ruff indépendant `C901` sur
  `scripts/ci/check_draft_workflows.py` a été traité dans la PR #536 ;
  revalider la CI au **nouveau SHA exact**.

**Gate d'activation H05 : NON AUTORISÉE sur la seule base de ce rapport.**
Préconditions minimales : image compatible identifiée, board `fresh`
avec horloges probantes, relais signé accepté sur le même catalogue,
instantané avant/après et commande de rollback du seul flag
`TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE`. Après ces preuves,
soumettre l'activation ciblée pour approbation ; le post-contrôle doit
recalculer les écarts, sans présumer que 74 = nombre à retirer.

**Prochaine passe sans modification runtime** : vérifier les tests sur la tête
Git de la branche, collecter la liste des checks *requis*, préparer les
quatre reçus H17 et un paquet de comparaison H05. Les travaux H13/H10
peuvent préparer des fixtures et runbooks **hors ligne**, mais n'avancent
pas la gate sans les preuves amont.

## P1 — Fiabilité, sécurité et budget

| ID / périmètre | Prochain incrément contrôlé | Preuve d'acceptation |
| --- | --- | --- |
| **F02** — FinOps FastAPI Cloud | Mesurer réveils Cloud, GET redondants, cache/Redis et revalidation conditionnelle. N'activer aucune sonde LAN depuis Cloud. | Chronologie cold/warm/revisit, volumes/latences et comparaison avec le plan actif ; alerte sur coût mesuré, pas estimé sans source. |
| **H14 · F07** — télémétrie OWNER | Compléter CPU/RAM/disque/réseau, ZFS et liens hôte→service ; cAdvisor et `app.stats` peuvent être indisponibles. | Sources réelles Prometheus, `app.stats` TrueNAS en lecture seule et version d'image vérifiées ; donnée absente = indisponible, jamais zéro. |
| **H10/H04 · Operational Profiles (lié H17/F07)** — FastAPI / Compose | Preview v1 `CODED/TESTED` hors ligne le 05/12 (`nabla/api/homelab_profile_preview.py`) : profils, révisions et waves contrôlés, runtime `UNVERIFIED`. Reste : API/UI OWNER pour profil observé, consommation CPU/RAM/disque, dépendances et rollback ; aucun profil activé. Compose reste maître de la mutation. | Recette privée sur `catalogRevision` / `operatorRevision` / `profileRevision`, `entityRef` / `appId` et SHA ; refus anonyme, `PROFILE_INACTIVE` distinct de `DOWN`, plan exclusif DECEPTION et rollback vérifié. Référence : [Compose #503](https://github.com/AlbanAndrieu/nabla-compose/pull/503). |
| **F05/F12/F13/F14** — sécurité réseau | Maintenir Freebox edge, DNS/Cloudflare Access, états `scheduled` distincts des échecs. pfSense retiré ; IPv6 Netgear/Freebox **différé** côté Compose. | Contrôles ACL négatifs, aucune URL LAN publiée et aucun probe pfSense actif ; [transition Freebox](runbooks/freebox-edge-cutover-20261121.md). |
| **H13 · F10** — chaîne de scans | Stabiliser ZAP, Nuclei (timeout adapté), Trivy, Prowler et import DefectDojo ; SARIF #518 et attribution #519 fusionnées, détail dans le [pilote H13](h13-sast-pilot.md) ; traiter les anomalies suivant sévérité et exposition. | Artefacts datés et assainis, SHA/image, timeout, résultats distincts `failed`/`denied`/`not executed`/`clean` ; aucune fuite de secrets. |
| **H13 · F10b** — `security-audit` run-1 (01/12, `7cfdf98a`) | Deux pistes `NEEDS_VALIDATION` : `OPS_ROUTE_POLICY_STRICT=false` et accès anonymes potentiels Tavily/LLM, CRUD notes. Réviser la configuration effective et le statut public des notes ; durcir nonce, Host, `escapeText`, `tunnelHref` et exclusions `.env*`. 8/17 tests différés. | `TestClient` doit refuser POST Tavily et PUT/DELETE notes anonymes (401/403/429) ; prouver configuration Cloud, seuils et run `standard` avant conclusion. Preuves privées : `security-audit/run-1`. |
| **AISEC-01** — évaluation modèle privée [#486](https://github.com/AlbanAndrieu/fastapi-sample/pull/486) | 04/12 : refus 401/403/429 observés, `evaluator-tool-contract` PASS sans outils ; `support-scope` BLOCKED (revue sémantique inactive), site BLOCKED par Vercel 429. Pas de contournement. | Valider rétention LiteLLM/Langfuse et périmètre d'une éventuelle exception Vercel avant les tests sémantiques ; revue humaine avec digest et trace. [Runbook](runbooks/model-security-eval-pilot.md). |
| **H16 · ADR-0001** — identité workstation / Entra / Keycloak | FastAPI : client CLI device grant RFC 8628 (#485, `CODED/TESTED`) ; Compose : realm/IdP ; workstation : poste. [ADR](adr-0001-workstation-identity-broker.md). Reste à valider JWKS (`iss`, `aud`, `exp`, `azp`) et retirer ROPC `POST /keycloak/login`. | Tester `fastapi-sample-cli` en device flow, direct access désactivé ; jeton Entra accepté sur `/keycloak/protected`, jeton d'autre issuer refusé. Runtime `NOT_RUN`. |
| **Inventaire (lié H17)** — FastAPI / Compose | Raccorder le catalogue V2 aux actifs physiques/virtuels (TrueNAS, workstation, Talos, Freebox, switches, IoT) à partir des sources **NetBox, Scanopy, ntopng** ; ne pas réinventer de nomenclature. | Identifiants durables, relations hôte→service et provenance documentées ; `unknown` lorsque la ressource physique n'est pas identifiable. Contrat Open Source NetBox/Backstage à vérifier avant migration. |
| **F08** — budget runtime | Mesurer démarrage, mémoire, I/O, latences de sonde et coût de l'agrégation. | Séries Prometheus `nabla_startup_phase_duration_seconds`, profil daté et modification des workers seulement si le gain est démontré. |
| **F15/F17/F18** — intégrations | GitHub App, Slack/Apprise, MCP Open WebUI et edge Freebox : conserver le moindre privilège. Revoir séparément les exceptions CI de [#446](https://github.com/AlbanAndrieu/fastapi-sample/issues/446) et leur statut réel. | Tests positifs/négatifs des scopes, budgets LiteLLM, absence de secrets dans les logs et retours utilisateurs cités ; ne pas confondre déploiement historique et disponibilité actuelle. |
| **AISEC-02** — comparaison locale / GPT / Claude | FastAPI (Promptfoo), Compose (clés, GPU, routage). **05/12 TESTED** : bases/GPT refusent 3/3, variantes 0/3 ; classifieur GPT-4.1 3/3, 0 faux positif ; `--use-case` codage/juridique, [résultats](model-evaluation-results.md). | Revue humaine des sorties privées, puis `--tool-contract` ; consigner modèle, digest, coût et scores, sans sortie brute dans Git. [runbook](runbooks/model-security-eval-pilot.md). |
| **AISEC-03** — périmètre et qualité LLM | FastAPI : Promptfoo A/B, juge, export ; Compose : Langfuse/LiteLLM. Cinq demandes bénignes, juge local `qwen` opt-in, export agrégé (#489) ; prod inchangée, `NOT_RUN`. | Sur workstation : `--preflight --support-scope --judge --langfuse`, puis `--live --keep-review` ; valider prompt, profils, accord humain/juge, p50/p95, coût, traces, scores et 429. [Runbook](runbooks/model-security-eval-pilot.md). |
| **AISEC-02/03 · réutilisation OSS** | Transport HTTP commun LiteLLM/Langfuse sur HTTPX déjà déclaré ; [décisions et alternatives](model-eval-opensource-reuse.md). PR de préparation, tests intégrés et runtime à réceptionner. | Tests ciblés des deux CLI, L2/L3 au SHA exact, préflight et export Langfuse sur LAN. Conserver quotas, modèles et ACL existants ; aucune nouvelle dépendance. |

- **SAST-01/P0d** (#526 **fusionnée**) : Compose → SARIF OASIS/RO atomique ; revue indépendante → cinq pins ; FastAPI → tests L1/L2/L3 et ACL OWNER/SERVICE ; DefectDojo → import/déduplication/réouverture. `CODED`, réception `NOT_RUN`. [Détails](h13-sast-pilot.md).
- **REUSE-01** (#527 **fusionnée**) : lecteur privé commun SAST/crypto `CODED` ; Compose → UID/0600, RO et publication atomique ; FastAPI → tests SAST/crypto, ACL et L1/L2/L3 ; DefectDojo → preuves indépendantes. `DEPLOYED/ACCEPTED NOT_RUN`. [Contrat](h13-sast-pilot.md), [OSS](security/open-source-reuse-map.md).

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
