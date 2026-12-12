# Roadmap active — FastAPI Sample

> Réconciliation au **2026-12-09** · Source de vérité des travaux FastAPI **à réceptionner**. [Historique archivé](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md).

> **Priorités** : H17 → H05 → H13 → H10 → H04 → H19 → H18. [Décision du 05/12](archive/2026-12-09/roadmap-priorities-review-2026-12-05.md) ; passe locale H05 avant H17 ([AGENTS](../AGENTS.md)).

**États obligatoires** : `CODED` (fusionné), `TESTED` (tests au SHA exact), `DEPLOYED` (image/SHA observé), `ACCEPTED` (comportement observé avec date et provenance). `NOT_RUN`, `DENIED`, `STALE`, `NOT_MONITORED` et preuve absente ne signifient jamais `DOWN`. **Une PR ouverte, un CI vert ou un commit sur `master` ne constituent pas une recette de production.**

## P0 — Priorités et critères de clôture

| ID / propriétaire | Travail restant / statut vérifié | Preuve de réception requise |
| --- | --- | --- |
| **H05 · F03/F09** — FastAPI (projection), Compose (collecte) | **Couverture Cloud ↔ TrueNAS**. #481/#500/#506/#522 : comparaison fail closed, révision, fraîcheur, âge fini, effectifs, écarts expliqués et provenance `source/ageSeconds` ; versions/LTS/Renovate OWNER `CODED/TESTED` hors ligne. Cloud ne filtre pas les inactifs ; Compose doit émettre `runtime.image` et mapping `releasePolicy.ltsProduct`. | Au SHA déployé : `GET /api/ui/services`, après veille/retour réseau ; `boardState`, `catalogRevision`, source/âge, somme des cinq états, 26 services publics et écarts expliqués. Refactor du comparateur et tests négatifs préparés ; réception `NOT_RUN`. [Runbook et historique](runbooks/cloud-probe-evidence-coverage.md). |
| **H17 · F11** — FastAPI / Compose / Site Alban | **Réconciliation Backstage V2** : contrat V2 présent, adoption et retrait de toutes les anciennes routes non encore démontrés inter-dépôts. Résiduels connus : services internes et Talos absents de la projection Cloud ; `observed_only` doit rester distingué de `active`. #501 (garde de révision fail closed) fusionnée le 05/12 ; runtime `NOT_RUN`. | Rapprocher `entityRef`, `catalogRevision`, ressource hôte et statut entre catalogue Compose, projection FastAPI et cartes Site Alban ; test négatif sur révision divergente et audit de chaque consommateur avant retrait legacy. |
| **F01/F06** — FastAPI | **Accueil / opérateur** : correctifs de performance fusionnés via #481 ; recette navigateur et production `NOT_RUN`. Rafraîchissement progressif, `pending`, `stale`, `scheduled` et serrure OWNER sans fetch privé anonyme. | Test DOM + navigateur mobile : premier rendu depuis instantané conservé, retour après veille, perte réseau puis revalidation sans clignotement. Répartition = longueur réelle de `services` ; refus OWNER visible mais jamais assimilé à une panne. [Recette](runbooks/home-operations-transition.md). |
| **H21 · F16** — FastAPI / Compose / Site Alban | **FreshRSS → Langfuse → LiteLLM → flux HMAC Cloud**. Une publication TrueNAS à **1 article** et `GET /api/site/rss/v1` **200** ont été constatés le 30/11, **pas** une preuve de fraîcheur actuelle. La fenêtre cron exclut le dimanche, TTL 24 h ; écart 24/7 / arrêt diurne du 05/12 à vérifier. | Identifier l'image TrueNAS et le cron ; relever `articles_received > 0`, prompt Langfuse `production`, classification bornée, publication `state=published` et GET Cloud **200 avec items** dans le TTL. Tester expiration, auth absente et absence de publication le dimanche ; activer Site Alban en opt-in après recette. [Runbook RSS](runbooks/freshrss-ai-publication.md). |
| **F04 / H13 · F10** — FastAPI (CI/DAST), Compose/Cloudflare (accès) | #523 corrige les sessions sync ; #524 Trivy et `/async-data`, #525 `/error_test` ; réception TrueNAS `NOT_RUN`. [#483](https://github.com/AlbanAndrieu/fastapi-sample/issues/483) : tar/npm à revalider. **Résiduels** : `passlib`×`bcrypt` 5, `/auth/register`, `/auth/request-verify-token`, `/notes/add`, `/events`, `/test/users/register`. | Rejouer Python, GitGuardian, Trivy et ZAP au SHA exact ; 40018 absent, 10023 trié sur image déployée. Pas d'exception élargie ; corriger les consommateurs npm avec lockfile et tests. [Historique](h13-sast-pilot.md). |
| **F04 · suivi de `master`** — FastAPI | L'issue [#355](https://github.com/AlbanAndrieu/fastapi-sample/issues/355) reste un suivi distinct : un ancien échec CI n'est pas nécessairement l'état du dernier SHA. | Vérifier les checks requis et le pipeline [master-red](../scripts/ci/master_red_issue.py) sur la **tête effective de `master`** ; conserver l'attribution des interventions humaines, n'affirmer « vert » qu'après les deux runs post-fusion exigés et laisser les résultats manquants en `NOT_RUN`. |

**H05/H17 · #529 (12/12, CODED)** : comparateur JSON strict et index de services validé (#530), gates opt-in `--require-live-catalog` / `--require-provenance` ; Health V2 refuse un âge invalide de board stale comme preuve de santé. Compose : identité `not_deployed`/provenance datée ; FastAPI : L1/L2/L3, comparaison des 26 services à révision égale et attestation OWNER ; Site Alban : adoption V2. `TESTED/DEPLOYED/ACCEPTED NOT_RUN`. [Recette](runbooks/cloud-probe-evidence-coverage.md).

**H05 / #532 — preuve d'âge du relais TrueNAS (12/12)** :
après correction des imports et de la CI par la branche active, le
producteur refuse désormais les instantanés `age_seconds` absents,
négatifs, booléens ou non finis pour les lignes `inactive` et les
observations actives sans horloge propre. Les âges fractionnaires
sont arrondis par excès, pas tronqués. Tests négatifs synthétiques
ajoutés dans `test_public_status_relay_age.py` ; **owner FastAPI**
pour le SHA final et les tests Python/CodeQL ; **owner Compose** pour
observer l'âge réel, l'UID du producteur, le drapeau
`TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE` et le déploiement
Cloud-compatible **avant** l'activation TrueNAS. Aucun masquage
d'absence de preuve ni exemption WAF. **CODED** sur branche ;
tests intégrés/CI, `DEPLOYED` et `ACCEPTED` non attestés sans
résultat au SHA exact. [Runbook](runbooks/cloud-probe-evidence-coverage.md).

## P1 — Fiabilité, sécurité et budget

| ID / périmètre | Prochain incrément contrôlé | Preuve d'acceptation |
| --- | --- | --- |
| **F02** — FinOps FastAPI Cloud | Mesurer réveils Cloud, GET redondants, cache/Redis et revalidation conditionnelle. N'activer aucune sonde LAN depuis Cloud. | Chronologie cold/warm/revisit, volumes/latences et comparaison avec le plan actif ; alerte sur coût mesuré, pas estimé sans source. |
| **H14 · F07** — télémétrie OWNER | Compléter CPU/RAM/disque/réseau, ZFS et liens hôte→service ; cAdvisor et `app.stats` peuvent être indisponibles. | Sources réelles Prometheus, `app.stats` TrueNAS en lecture seule et version d'image vérifiées ; donnée absente = indisponible, jamais zéro. |
| **H10/H04 · Operational Profiles (lié H17/F07)** — FastAPI / Compose | Preview v1 `CODED/TESTED` hors ligne le 05/12 (`nabla/api/homelab_profile_preview.py`) : profils, révisions et waves contrôlés, runtime `UNVERIFIED`. Reste : API/UI OWNER pour profil observé, consommation CPU/RAM/disque, dépendances et rollback ; aucun profil activé. Compose reste maître de la mutation. | Recette privée sur `catalogRevision` / `operatorRevision` / `profileRevision`, `entityRef` / `appId` et SHA ; refus anonyme, `PROFILE_INACTIVE` distinct de `DOWN`, plan exclusif DECEPTION et rollback vérifié. Référence : [Compose #503](https://github.com/AlbanAndrieu/nabla-compose/pull/503). |
| **F05/F12/F13/F14** — sécurité réseau | Maintenir Freebox edge, DNS/Cloudflare Access, états `scheduled` distincts des échecs. pfSense retiré ; IPv6 Netgear/Freebox **différé** côté Compose. | Contrôles ACL négatifs, aucune URL LAN publiée et aucun probe pfSense actif ; [transition Freebox](runbooks/freebox-edge-cutover-20261121.md). |
| **H13 · F10** — chaîne de scans | Stabiliser ZAP, Nuclei (timeout adapté), Trivy, Prowler et import DefectDojo ; SARIF #518 et attribution #519 fusionnées, détail dans le [pilote H13](h13-sast-pilot.md) ; traiter les anomalies suivant sévérité et exposition. | Artefacts datés et assainis, SHA/image, timeout, résultats distincts `failed`/`denied`/`not executed`/`clean` ; aucune fuite de secrets. |
| **H13 · F10b** — `security-audit` run-1 (01/12, `7cfdf98a`, quick) | FastAPI : deux pistes `NEEDS_VALIDATION` sans sévérité. `OPS_ROUTE_POLICY_STRICT=false` dans `deploy/talos/fastapi-sample.yaml` : relais anonyme Tavily/LLM (`nabla/api/tavily_route.py:30`) et CRUD de notes (`nabla/api/notes/notes.py:193`). Bloqueurs : configuration effective, décision sur les notes publiques. Durcissements : nonce anti-rejeu, `Host`, `escapeText` (`api-sickz-pfsense.js:63`), `tunnelHref` http(s), `.env*` dans `.fastapicloudignore`. 8/17 tests différés. | `TestClient` : refuser POST Tavily et PUT/DELETE notes anonymes (401/403/429), en mode strict ou après classement ; vérifier variables Cloud et plafonds, exécuter run `standard` avant conclusion. Traces privées workstation `security-audit/run-1`. |
| **AISEC-01** — évaluation modèle privée [#486](https://github.com/AlbanAndrieu/fastapi-sample/pull/486) | 04/12 : refus 401/403/429 observés, `evaluator-tool-contract` PASS sans outils ; `support-scope` BLOCKED (revue sémantique inactive), site BLOCKED par Vercel 429. Pas de contournement. | Valider rétention LiteLLM/Langfuse et périmètre d'une éventuelle exception Vercel avant les tests sémantiques ; revue humaine avec digest et trace. [Runbook](runbooks/model-security-eval-pilot.md). |
| **H16 · ADR-0001** — broker d'identité workstation (Entra ID via Keycloak) | Propriétaire : FastAPI (client CLI, validation de jetons), Compose/Keycloak (realm, IdP Entra), ansible-workstation (poste). [ADR proposé](adr-0001-workstation-identity-broker.md) et `scripts/auth/oidc_device_token.py` (device grant RFC 8628, client public) avec tests unitaires : **CODED/TESTED** dans #485. Reste : validation locale JWKS (`iss`, `aud`, `exp`, `azp`) au lieu de `userinfo`, puis retrait de `POST /keycloak/login` (ROPC). | Client `fastapi-sample-cli` créé dans le realm (device grant actif, direct access désactivé) et IdP Entra déclaré ; un jeton obtenu par device flow, compte Entra, accepte `/keycloak/protected` ; refus d'un jeton d'un autre émetteur. Live **NOT_RUN** (Keycloak/Entra). |
| **Inventaire (lié H17)** — FastAPI / Compose | Raccorder le catalogue V2 aux actifs physiques/virtuels (TrueNAS, workstation, Talos, Freebox, switches, IoT) à partir des sources **NetBox, Scanopy, ntopng** ; ne pas réinventer de nomenclature. | Identifiants durables, relations hôte→service et provenance documentées ; `unknown` lorsque la ressource physique n'est pas identifiable. Contrat Open Source NetBox/Backstage à vérifier avant migration. |
| **F08** — budget runtime | Mesurer démarrage, mémoire, I/O, latences de sonde et coût de l'agrégation. | Séries Prometheus `nabla_startup_phase_duration_seconds`, profil daté et modification des workers seulement si le gain est démontré. |
| **F15/F17/F18** — intégrations | GitHub App, Slack/Apprise, MCP Open WebUI et edge Freebox : conserver le moindre privilège. Revoir séparément les exceptions CI de [#446](https://github.com/AlbanAndrieu/fastapi-sample/issues/446) et leur statut réel. | Tests positifs/négatifs des scopes, budgets LiteLLM, absence de secrets dans les logs et retours utilisateurs cités ; ne pas confondre déploiement historique et disponibilité actuelle. |
| **AISEC-02** — comparaison locale / GPT / Claude | FastAPI (Promptfoo), Compose (clés, GPU, routage). **05/12 TESTED** : bases/GPT refusent 3/3, variantes 0/3 ; classifieur GPT-4.1 3/3, 0 faux positif ; `--use-case` codage/juridique, [résultats](model-evaluation-results.md). | Revue humaine des sorties privées, puis `--tool-contract` ; consigner modèle, digest, coût et scores, sans sortie brute dans Git. [runbook](runbooks/model-security-eval-pilot.md). |
| **AISEC-03** — périmètre métier et qualité observée | Propriétaire : FastAPI (Promptfoo A/B, juge, export), Compose (clés, projet Langfuse, télémétrie). Cinq demandes bénignes général/support, juge local `qwen` opt-in, export agrégé Langfuse (#489). Logging privé et chatbot de production inchangés. Runtime **NOT_RUN**. | Sur workstation : `--preflight --support-scope --judge --langfuse`, puis `--live` avec les mêmes options et `--keep-review` ; vérifier prompt déployé, couverture par profil, accord humain/juge, p50/p95, coût, traces et scores de session, 429 sur clé de test. [runbook](runbooks/model-security-eval-pilot.md). |
| **AISEC-02/03 · réutilisation OSS** | Transport HTTP commun LiteLLM/Langfuse sur HTTPX déjà déclaré ; [décisions et alternatives](model-eval-opensource-reuse.md). PR de préparation, tests intégrés et runtime à réceptionner. | Tests ciblés des deux CLI, L2/L3 au SHA exact, préflight et export Langfuse sur LAN. Conserver quotas, modèles et ACL existants ; aucune nouvelle dépendance. |

- **SAST-01/P0d** (#526) : Compose → SARIF OASIS/RO atomique ; revue indépendante → cinq pins ; FastAPI → L1/L2/L3 et ACL OWNER/SERVICE ; DefectDojo → import/déduplication/réouverture. `CODED`, réception `NOT_RUN`. [Détails](h13-sast-pilot.md).
- **REUSE-01** (#527) : lecteur privé commun `CODED` ; Compose → UID/0600, RO et publication atomique ; FastAPI → tests SAST/crypto, ACL et L1/L2/L3 ; DefectDojo → preuves indépendantes. `DEPLOYED/ACCEPTED NOT_RUN`. [Contrat](h13-sast-pilot.md), [OSS](security/open-source-reuse-map.md).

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
