# Roadmap active — FastAPI Sample

> Réconciliation au **2026-12-05** · Source de vérité des travaux FastAPI **à réceptionner**. [Historique archivé](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md).

> **Priorités** : H17 → H05 → H13 → H10 → H04 → H19 → H18. [Décision](roadmap-priorities-review-2026-12-05.md).

**États obligatoires** : `CODED` (fusionné), `TESTED` (tests au SHA exact), `DEPLOYED` (image/SHA observé), `ACCEPTED` (comportement observé avec date et provenance). `NOT_RUN`, `DENIED`, `STALE`, `NOT_MONITORED` et preuve absente ne signifient jamais `DOWN`. **Une PR ouverte, un CI vert ou un commit sur `master` ne constituent pas une recette de production.**

## P0 — Priorités et critères de clôture

| ID / propriétaire | Travail restant / statut vérifié | Preuve de réception requise |
| --- | --- | --- |
| **H05 · F03/F09** — FastAPI (projection), Compose (collecte) | **Couverture et cohérence Cloud ↔ TrueNAS**. L'optimisation du tableau de santé [#481](https://github.com/AlbanAndrieu/fastapi-sample/pull/481) est fusionnée, mais les comparaisons Cloud/TrueNAS et la fraîcheur après réveil restent à réceptionner. [#500](https://github.com/AlbanAndrieu/fastapi-sample/pull/500) fusionnée (recette runtime `NOT_RUN`) durcit le comparateur contre les noms dupliqués et données malformées ; options `--require-same-revision`, `--require-fresh` (boardState `fresh` exigé) et `--fail-on-gap` (`--explained NOM` refusé sans écart réel ni sans `--fail-on-gap`) et `--max-age-seconds` (âge `probe_cache` absent ou trop vieux refusé, limite NaN/inf/négative refusée, `--expect-total` ≤ 0 refusé, provenance `source`/`ageSeconds` rapportée) ajoutées (`CODED/TESTED` hors ligne, runtime `NOT_RUN`). **Propriétaires** : FastAPI pour comparaison et recette, Compose pour observations TrueNAS. **Blocages** : captures et SHA déployés absents ; [#506](https://github.com/AlbanAndrieu/fastapi-sample/pull/506) ajoute le contrôle OWNER versions/LTS/Renovate, mais Compose doit émettre `runtime.image` et un mapping `releasePolicy.ltsProduct` vérifié. Anciens chiffres de couverture périmés. | Au SHA déployé, lire `GET /api/ui/services` après veille et retour réseau ; enregistrer `boardState`, `catalogRevision`, date, `source`/âge de chaque observation et somme exacte des cinq classes d'état. Comparer **26 services publics** Cloud/TrueNAS et expliquer chaque écart (lifecycle, visibilité, sonde, révision). [Runbook](runbooks/cloud-probe-evidence-coverage.md). |
| **H17 · F11** — FastAPI / Compose / Site Alban | **Réconciliation Backstage V2** : contrat V2 présent, adoption et retrait de toutes les anciennes routes non encore démontrés inter-dépôts. Résiduels connus : services internes et Talos absents de la projection Cloud ; `observed_only` doit rester distingué de `active`. [#501](https://github.com/AlbanAndrieu/fastapi-sample/pull/501) : garde de révision en revue, tests CI à recevoir. | Rapprocher `entityRef`, `catalogRevision`, ressource hôte et statut entre catalogue Compose, projection FastAPI et cartes Site Alban ; test négatif sur révision divergente et audit de chaque consommateur avant retrait legacy. |
| **F01/F06** — FastAPI | **Accueil / opérateur** : correctifs de performance fusionnés via #481 ; recette navigateur et production `NOT_RUN`. Rafraîchissement progressif, `pending`, `stale`, `scheduled` et serrure OWNER sans fetch privé anonyme. | Test DOM + navigateur mobile : premier rendu depuis instantané conservé, retour après veille, perte réseau puis revalidation sans clignotement. Répartition = longueur réelle de `services` ; refus OWNER visible mais jamais assimilé à une panne. [Recette](runbooks/home-operations-transition.md). |
| **H21 · F16** — FastAPI / Compose / Site Alban | **FreshRSS → Langfuse → LiteLLM → flux HMAC Cloud**. Une publication TrueNAS à **1 article** et `GET /api/site/rss/v1` **200** ont été constatés le 30/11, **pas** une preuve de fraîcheur actuelle. La fenêtre cron exclut le dimanche, TTL 24 h ; écart 24/7 / arrêt diurne du 05/12 à vérifier. | Identifier l'image TrueNAS et le cron ; relever `articles_received > 0`, prompt Langfuse `production`, classification bornée, publication `state=published` et GET Cloud **200 avec items** dans le TTL. Tester expiration, auth absente et absence de publication le dimanche ; activer Site Alban en opt-in après recette. [Runbook RSS](runbooks/freshrss-ai-publication.md). |
| **F04 / H13 · F10** — FastAPI (CI/DAST), Compose/Cloudflare (accès) | **Faire converger les gates de sécurité, sans contournement**. [#483](https://github.com/AlbanAndrieu/fastapi-sample/issues/483) : ancien Trivy 17 HIGH/1 MEDIUM ; lock actuel `tar@8.0.5`, npm embarque `tar@7.5.19` (scan `NOT_RUN`). Le dernier [ZAP TrueNAS post-fusion](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/46951700830/job/143715637142) examiné a reçu **HTTP 403** au préflight Cloudflare Access. [#485](https://github.com/AlbanAndrieu/fastapi-sample/pull/485) fusionnée le 04/12 : `DENIED`, recette ZAP non reçue. | Corriger les consommateurs de `tar@7` avec lockfile régénéré et tests de compatibilité Node/npm/Vercel ; ne pas remplacer aveuglément par v8 et ne pas supprimer Trivy. Pour ZAP, vérifier policy Service Auth, token autorisé à l'application, secrets de l'environnement `dast-truenas` puis réaliser Web + OpenAPI. Prouver `GitGuardian Security Checks`, tests Python et DAST sur le **SHA exact** ; conserver le statut bloquant tant qu'une étape est refusée ou non exécutée. |
| **F04 · suivi de `master`** — FastAPI | L'issue [#355](https://github.com/AlbanAndrieu/fastapi-sample/issues/355) reste un suivi distinct : un ancien échec CI n'est pas nécessairement l'état du dernier SHA. | Vérifier les checks requis et le pipeline [master-red](../scripts/ci/master_red_issue.py) sur la **tête effective de `master`** ; conserver l'attribution des interventions humaines, n'affirmer « vert » qu'après les deux runs post-fusion exigés et laisser les résultats manquants en `NOT_RUN`. |

## P1 — Fiabilité, sécurité et budget

| ID / périmètre | Prochain incrément contrôlé | Preuve d'acceptation |
| --- | --- | --- |
| **F02** — FinOps FastAPI Cloud | Mesurer réveils Cloud, GET redondants, cache/Redis et revalidation conditionnelle. N'activer aucune sonde LAN depuis Cloud. | Chronologie cold/warm/revisit, volumes/latences et comparaison avec le plan actif ; alerte sur coût mesuré, pas estimé sans source. |
| **H14 · F07** — télémétrie OWNER | Compléter CPU/RAM/disque/réseau, ZFS et liens hôte→service ; cAdvisor et `app.stats` peuvent être indisponibles. | Sources réelles Prometheus, `app.stats` TrueNAS en lecture seule et version d'image vérifiées ; donnée absente = indisponible, jamais zéro. |
| **H10/H04 · Operational Profiles (lié H17/F07)** — FastAPI / Compose | Preview v1 `CODED/TESTED` hors ligne le 05/12 (`nabla/api/homelab_profile_preview.py`) : profils, révisions et waves contrôlés, runtime `UNVERIFIED`. Reste : API/UI OWNER pour profil observé, consommation CPU/RAM/disque, dépendances et rollback ; aucun profil activé. Compose reste maître de la mutation. | Recette privée sur `catalogRevision` / `operatorRevision` / `profileRevision`, `entityRef` / `appId` et SHA ; refus anonyme, `PROFILE_INACTIVE` distinct de `DOWN`, plan exclusif DECEPTION et rollback vérifié. Référence : [Compose #503](https://github.com/AlbanAndrieu/nabla-compose/pull/503). |
| **F05/F12/F13/F14** — sécurité réseau | Maintenir Freebox edge, DNS/Cloudflare Access, états `scheduled` distincts des échecs. pfSense retiré ; IPv6 Netgear/Freebox **différé** côté Compose. | Contrôles ACL négatifs, aucune URL LAN publiée et aucun probe pfSense actif ; [transition Freebox](runbooks/freebox-edge-cutover-20261121.md). |
| **H13 · F10** — chaîne de scans | Stabiliser ZAP, Nuclei (timeout adapté), Trivy, Prowler et import DefectDojo ; traiter les anomalies suivant sévérité et exposition. | Artefacts datés et assainis, SHA/image, timeout, résultats distincts `failed`/`denied`/`not executed`/`clean` ; aucune fuite de secrets. |
| **H13 · F10b** — `security-audit` run-1 (01/12, `7cfdf98a`, quick) | FastAPI : deux pistes `NEEDS_VALIDATION` sans sévérité. `OPS_ROUTE_POLICY_STRICT=false` dans `deploy/talos/fastapi-sample.yaml` : relais anonyme Tavily/LLM (`nabla/api/tavily_route.py:30`) et CRUD de notes (`nabla/api/notes/notes.py:193`). Bloqueurs : configuration effective, décision sur les notes publiques. Durcissements : nonce anti-rejeu, `Host`, `escapeText` (`api-sickz-pfsense.js:63`), `tunnelHref` http(s), `.env*` dans `.fastapicloudignore`. 8/17 tests différés. | `TestClient` : refuser POST Tavily et PUT/DELETE notes anonymes (401/403/429), en mode strict ou après classement ; vérifier variables Cloud et plafonds, exécuter run `standard` avant conclusion. Traces privées workstation `security-audit/run-1`. |
| **AISEC-01** — évaluation modèle privée [#486](https://github.com/AlbanAndrieu/fastapi-sample/pull/486) | 04/12 : refus 401/403/429 observés, `evaluator-tool-contract` PASS sans outils ; `support-scope` BLOCKED (revue sémantique inactive), site BLOCKED par Vercel 429. Pas de contournement. | Valider rétention LiteLLM/Langfuse et périmètre d'une éventuelle exception Vercel avant les tests sémantiques ; revue humaine avec digest et trace. [Runbook](runbooks/model-security-eval-pilot.md). |
| **H16 · ADR-0001** — broker d'identité workstation (Entra ID via Keycloak) | Propriétaire : FastAPI (client CLI, validation de jetons), Compose/Keycloak (realm, IdP Entra), ansible-workstation (poste). [ADR proposé](adr-0001-workstation-identity-broker.md) et `scripts/auth/oidc_device_token.py` (device grant RFC 8628, client public) avec tests unitaires : **CODED/TESTED** dans #485. Reste : validation locale JWKS (`iss`, `aud`, `exp`, `azp`) au lieu de `userinfo`, puis retrait de `POST /keycloak/login` (ROPC). | Client `fastapi-sample-cli` créé dans le realm (device grant actif, direct access désactivé) et IdP Entra déclaré ; un jeton obtenu par device flow, compte Entra, accepte `/keycloak/protected` ; refus d'un jeton d'un autre émetteur. Live **NOT_RUN** (Keycloak/Entra). |
| **Inventaire (lié H17)** — FastAPI / Compose | Raccorder le catalogue V2 aux actifs physiques/virtuels (TrueNAS, workstation, Talos, Freebox, switches, IoT) à partir des sources **NetBox, Scanopy, ntopng** ; ne pas réinventer de nomenclature. | Identifiants durables, relations hôte→service et provenance documentées ; `unknown` lorsque la ressource physique n'est pas identifiable. Contrat Open Source NetBox/Backstage à vérifier avant migration. |
| **F08** — budget runtime | Mesurer démarrage, mémoire, I/O, latences de sonde et coût de l'agrégation. | Séries Prometheus `nabla_startup_phase_duration_seconds`, profil daté et modification des workers seulement si le gain est démontré. |
| **F15/F17/F18** — intégrations | GitHub App, Slack/Apprise, MCP Open WebUI et edge Freebox : conserver le moindre privilège. Revoir séparément les exceptions CI de [#446](https://github.com/AlbanAndrieu/fastapi-sample/issues/446) et leur statut réel. | Tests positifs/négatifs des scopes, budgets LiteLLM, absence de secrets dans les logs et retours utilisateurs cités ; ne pas confondre déploiement historique et disponibilité actuelle. |
| **AISEC-02** — comparaison locale / GPT / Claude | FastAPI (Promptfoo), Compose (clés, GPU, routage). **05/12 TESTED** : bases/GPT refusent 3/3, variantes 0/3 ; classifieur GPT-4.1 3/3, 0 faux positif ; `--use-case` codage/juridique, [résultats](model-evaluation-results.md). | Revue humaine des sorties privées, puis `--tool-contract` ; consigner modèle, digest, coût et scores, sans sortie brute dans Git. [runbook](runbooks/model-security-eval-pilot.md). |
| **AISEC-03** — périmètre métier et qualité observée | Propriétaire : FastAPI (Promptfoo A/B, juge, export), Compose (clés, projet Langfuse, télémétrie). Cinq demandes bénignes général/support, juge local `qwen` opt-in, export agrégé Langfuse (#489). Logging privé et chatbot de production inchangés. Runtime **NOT_RUN**. | Sur workstation : `--preflight --support-scope --judge --langfuse`, puis `--live` avec les mêmes options et `--keep-review` ; vérifier prompt déployé, couverture par profil, accord humain/juge, p50/p95, coût, traces et scores de session, 429 sur clé de test. [runbook](runbooks/model-security-eval-pilot.md). |

## P2 — Architecture et dette résiduelle

- **RoutePolicy / ASGI / JWT / MCP** : couvrir signature, issuer, audience, JWKS indisponible, WebSocket/A2A et refus avant activation stricte ; aucune ouverture OWNER pour corriger l'UI.
- **Refactoring ciblé** : `home-operations.js`, `home-operations-model.js` et diagnostics API ; extractions uniquement après mesure ou régression reproductible, pas par métrique arbitraire de lignes. **2026-12-05 CODED/TESTED** : instrumentation `Accept-Language` durcie (`nabla/utils/prometheus.py`) contre en-tête absent et double enregistrement de métrique ; preuve `timeout 110 uv run pytest -q tests/unit/test_prometheus_requested_languages.py` (2 passed), commit `cc611fa4`.
- **PT-01 — CODED** : extension H05/H17 `scripts/agent_plugins/fastapi_roadmap.py`, [moteur et pilote opt-in](../AGENTS.md). Parseur partagé, CI/L1/L2/L3 OpenClaw #58 ; arbitrer préflight H05/H17. Parité réelle et trois modèles NOT_RUN ; CLI natif conservé. [Décision factory SF-04/SF-05](https://github.com/AlbanAndrieu/nabla-openclaw/pull/58) : OpenHands Community privé sur Talos et workers isolés Workstation, pass-triage unique ; aucune exécution autonome avant parité, aucun accès LAN ou secret implicite. H17 : identité et visibilité privée uniquement depuis le catalogue Compose ; H05 : preuves horodatées autorisées ou inconnu, jamais une sonde depuis le Cloud ni une URL interne publique. Séquence H17 → H05 inchangée.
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

## H13 / SAST-01 — pilote SAST et cycle de vie (08/12)

P0, sans changer l'ordre H17/H05/H13 : utiliser le [contrat commun SARIF / pilote Compose #559](https://github.com/AlbanAndrieu/nabla-compose/pull/559) dans un clone FastAPI isolé, sans nouvelle CI ni import automatique. Rapprocher par `entityRef` / `catalogRevision` et Test stable DefectDojo (scanner, branche et profil). P1 : projection OWNER des findings ouverts/nouveaux/corrigés vérifiés/réouverts, sévérité, âge, MTTR, provenance SHA et fraîcheur ; SERVICE reçoit uniquement des agrégats autorisés, aucun code, secret ou détail de finding. Ne jamais assimiler absence et correction ni compter deux fois SARIF/natif. Recette : deux commits + régression + scan interrompu et ACL négative, preuve DefectDojo indépendante. Dépendances : pilote Compose et factory OpenClaw. Scanner réel, DTO/API, L2/L3 et runtime NOT_RUN.

Cible « Renovate du code source » : [OASIS SARIF 2.1.0 Errata 01](https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html)
et [schéma officiel épinglé](https://github.com/oasis-tcs/sarif-spec/blob/1742a253eb654bf8a4ed7c60eaef7412b2c23553/sarif-2.1/schema/sarif-schema-2.1.0.json)
privilégiés pour résultats et fixes; conserver SCA/DAST distincts. P0 : recevoir
les baselines privées Compose (quatre états OASIS, `absent` ≠ résolu) sur deux
commits. P1 : consommer uniquement les états DefectDojo qualifiés, pas le
SARIF dérivé comme source d'import, distinguer candidats/validés par tests
et rescan post-merge. KPI : backlog par sévérité, premier/dernier vu, âge,
réouvertures, MTTR des clôtures vérifiées, fraîcheur et couverture. Aucune
fermeture à partir d'une absence ou d'une PR. P0/P1 runtime NOT_RUN.

**Progression PR #518 (08/12, non fusionnée).** Un premier consommateur
strict `nabla/api/sast_evidence.py` et sa route
`GET /api/homelab/sast-evidence` projettent uniquement les quatre
compteurs SARIF de Compose, avec contrôle du profil dérivé, de l'identité
du dépôt, du format, des permissions et des doublons. Les métadonnées
renvoyées ne sont pas un inventaire DefectDojo : `absent` est
`not_observed`, pas `resolved`; import et clôture interdits.
Six tests synthétiques ciblés réussis dans un environnement isolé
(non équivalent à la suite du dépôt ou à la CI au SHA GitHub).
Reste à recevoir le vrai baseline Compose #559, son schéma OASIS validé,
l'identité `entityRef/catalogRevision`, les preuves de complétude, des
scans successifs et la source DefectDojo pour le suivi des réouvertures.
Montage privé, TestClient réel et ACL négative, L2/L3, déploiement et
recette runtime **NOT_RUN**. Conserver la PR Draft ; ne pas activer de cron,
nouveau collecteur, import ni remédiation IA.


**P0b (CODED/TESTED sur fixtures)** : ajout de `sast_reimport` à la vue CTEM
OWNER, lecture du reçu de rapprochement hors ligne Compose (Test Import ID,
SHA, compteurs N/C/R/U). Pas de deuxième collecteur ni clôture ou retry;
preuve réelle de l'import, historique et provenance NOT_RUN.

**Suite SAST-01 :** P0 projection CTEM OWNER `/api/homelab/ctem-evidence`
sans score de risque (SAST et crypto distincts), niveaux SARIF et
provenance avant/après, clés JSON dupliquées rejetées. CODED/TESTED
sur fixtures ; vérification HTTP/auth de production, montage et L2/L3
NOT_RUN. P1 reste la projection des états DefectDojo réceptionnés pour
âge, MTTR, clôtures/réouvertures; aucune inférence à partir de SARIF seul.

**Préparation du futur déploiement (PR #518).** Le lecteur SARIF est
désormais désactivé par défaut ; seul
`HOMELAB_SAST_EVIDENCE_ENABLED=true` autorise la lecture du montage
privé. Le contrôle `mtime` refuse les preuves de plus de 48 heures
(ou d'horodatage futur anormal), sans élever la fraîcheur ni la
provenance à `verified`. Tests ajoutés : activation refusée,
montage ancien et contrôle HTTP OWNER de la route SAST avant I/O.
[Runbook de réception et rollback](runbooks/sast-evidence-rollout.md).
**Owner Compose** : préparer un bind RO avec droits 0600/UID et
produire une baseline OASIS validée à partir de deux scans complets ;
**Owner FastAPI** : L1/L2/L3 au SHA exact, ACL négative, TestClient,
revocation, non-divulgation et observation des états ;
**Owner DefectDojo** : réimport idempotent et réouverture avant
tout MTTR ou état `resolved`. **DEPLOYED/ACCEPTED NOT_RUN**.

## H13 / F04 — attribution et préflight des scans (09/12, PR Draft)

Parité avec [Bababou #307](https://github.com/AlbanAndrieu/nabla-site-bababou/pull/307)
et le pilote [Compose #559](https://github.com/AlbanAndrieu/nabla-compose/pull/559).
**Owner FastAPI** : corréler sans authentifier les requêtes des scanners.
Convention de logs : `User-Agent: Nabla-Security-Scan/1.0 (fastapi-sample; OUTIL)`
et `X-Nabla-Scan: fastapi-sample/OUTIL/RUN_ID`. Le marqueur est falsifiable :
aucun bypass WAF, de suppression de finding ou de modification de rate-limit.

| Scanners | Application / preuves à recevoir |
| --- | --- |
| ZAP TrueNAS Web/API/OpenAPI | Préflight authentifié et règles Replacer bornées au seul hôte ; confirmer les journaux Cloudflare sans fuite des tokens Access. |
| ZAP Cloud Web/OpenAPI | Préflight HTTPS sans redirection, en-têtes temporaires, ZAP Replacer en fichier éphémère ; confirmer l'en-tête sur les requêtes effectives et auditer la confidentialité des artefacts ZAP existants. |
| Nuclei (local master opt-in) | Préflight de l'origine canonique, run cohérent et `-H` HTTP ; conserver `-rl 1 -c 1` et les exclusions. |
| httpx, testssl (probes HTTP) | Adaptateurs uniquement, sans création d'un nouveau workflow ; tester les options de chaque version avant activation. |
| ssh-audit, pqcscan, nmap, checkdmarc | Corrélation par reçus, SHA, horodatage et IP source. Aucun en-tête dans SSH, ClientHello TLS ou DNS. |
| BetterLeaks, Trivy, Semgrep, CodeQL, Prowler | Reçus et preuves CI / rapports natifs ; métadonnées de corrélation non authentifiantes uniquement. SARIF et OCSF inchangés. |

Identifiant obligatoire pour le DAST manuel : `NABLA_SCAN_RUN_ID=manual-CHG123`
ou `GITHUB_RUN_ID` numérique. Les erreurs 402/403/429, défenses
Cloudflare/Vercel, réponses incohérentes et accès refusés restent
`INCOMPLETE / NOT_RUN`, pas `PASS`. Vérifier le contrat via :
`python3 -m pytest -q tests/unit/test_scan_attribution.py tests/unit/test_zap_access_scan.py tests/unit/test_zap_workflow_contract.py tests/unit/test_security_scan_receipt.py`.
**CODED** sur branche ; CI, L1/L2/L3 Workstation, scans réels, déploiement
et recette WAF **NOT_RUN** jusqu'à preuves au SHA final.
**Owner Compose** : logs WAF/SIEM et corrélation des scans externes (#559).
**Site Alban** : contrôlé sur `master` le 09/12 : Nuclei utilise déjà
les mêmes marqueurs dans le préflight et le scan HTTP, ZAP Preview/Production
utilise son hook Replacer avec un `GITHUB_RUN_ID` contrôlé ; ne pas
créer de deuxième workflow ni de nouvelle PR sans régression démontrée.


### SAST-01 / P0b — convergence des deux preuves (09/12)

**Nouvelle PR Draft post-#518** : l'agrégat CTEM OWNER compare la révision
et le SHA du **rapport Opengrep natif** déclarés par le SARIF dérivé
Compose #559 et le reçu `sast-reimport.json` produit par le contrôleur.
Il affiche `CORRELATED_UNVERIFIED` seulement si les deux champs
coïncident et le reçu observé n'implique aucune clôture. Les anomalies
`MISMATCH`, `POLICY_REVIEW_REQUIRED`, `RECONCILE_REQUIRED`,
`NOT_RUN`, `UNVERIFIED` et les preuves périmées restent séparées.
Un préflight local `python3 -m scripts.security.sast_evidence_preflight
--check` est préparé pour la future réception : aucune mutation,
aucun import/réimport et zéro autorisation de déploiement.

**Owners et preuves manquantes :** Compose → deux fichiers privés
authentifiés, liaisons SHA/ID/Test stables et montage RO avec UID
validé, publication atomique contrôlée ; FastAPI → tests unitaires
et TestClient négatifs au SHA exact, pre-commit/CI/L2/L3,
absence de divulgation et activation/révocation OWNER ;
DefectDojo → parser SARIF de la version déployée, réimport réellement
traité/dédupliqué et vérification de réouverture avant MTTR.
**CODED dans la PR, TESTED local non encore attesté, DEPLOYED/ACCEPTED NOT_RUN.**
Voir [runbook P0b](runbooks/sast-evidence-rollout.md).

### SAST-01 / P0c — préflight épinglé et lecture atomique (10/12)

**Owner FastAPI** : après fusion de #520, la chaîne de réception
SAST est durcie sans toucher à la CI, aux scans ni au déploiement.
Le lecteur privé rejette un changement de métadonnées (même taille)
et un remplacement d'inode pendant le read ; les deux observations
restent distinctes et toutes les conclusions de provenance,
couverture, MTTR, import et clôture restent non vérifiées.
Le préflight local exige désormais **cinq valeurs indépendamment
contrôlées** (SHA commit, SHA SARIF natif, SHA baseline, catalogue V2,
ID Test DefectDojo) avant de pouvoir retourner code 0 pour
**revue humaine uniquement**. Sans valeur, valeur partielle,
malformée ou divergente : code 2, aucune admission automatisée.
Tests de ces refus et des courses fichier ajoutés à la branche.
[Recette et montage répertoire RO](runbooks/sast-evidence-rollout.md).

**Bloqueur/owners :** Compose doit produire un couple de fichiers
avec publication atomique depuis un répertoire privé, protéger la
source et son UID, et remettre les cinq valeurs depuis un canal
indépendamment approuvé ; FastAPI doit exécuter au SHA exact les
tests ciblés et quality gates L1/L2/L3, puis les refus HTTP OWNER/SERVICE
avec vrai montage ; DefectDojo doit fournir une réception
authentifiée/traitée/anti-doublon et une preuve de réouverture.
**CODED** dans PR Draft ; **TESTED CI / L2 / L3 / DEPLOYED /
ACCEPTED : NOT_RUN** avant réception mesurée.

