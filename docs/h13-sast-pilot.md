# H13 — pilote SAST et attribution des scans

Déplacé de [la roadmap active](engineering-roadmap.md) (limite de taille). Sections #518 et #519, fusionnées le 09/12 ; runtime `NOT_RUN`.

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

**Progression PR #518 (fusionnée le 09/12).** Un premier consommateur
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
recette runtime **NOT_RUN**. Ne pas activer de cron,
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

## H13 / F04 — attribution et préflight des scans (09/12, #519 fusionnée)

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
**CODED** (#519 fusionnée le 09/12) ; CI, L1/L2/L3 Workstation, scans réels, déploiement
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

### SAST-01 / P0d — réception privée des attentes opérateur (12/12)

**Owner FastAPI** : après fusion des PR #518/#520/#521, le préflight
accepte un document JSON d'attentes approuvées par un canal indépendant,
conservé hors du montage `/run/nabla-ctem` et lu en mode 0600,
sans exposer les cinq pins via les arguments ou la sortie du CLI.
Refus en `PINS_UNVERIFIED` si fichier absent, public, périmé,
lié symboliquement, non canonique, trop volumineux ou invalide.
L'option reste hors ligne et ne modifie aucun rapport, pipeline,
contrôle DAST/SAST, état DefectDojo ou service.
Voir le [runbook de réception](runbooks/sast-evidence-rollout.md).

**Bloqueur/owners :** Compose doit fournir les artefacts canoniques
validés OASIS et le montage RO, plus le mécanisme de publication
atomique vérifié ; une revue indépendante doit fournir l'attestation
des cinq valeurs (commit, deux empreintes SARIF, catalogue et ID Test) ;
FastAPI doit recevoir les tests HTTP OWNER/SERVICE, L1/L2/L3 au SHA
exact et le contrôle de divergence ; DefectDojo doit fournir une
preuve d'import traité avec déduplication/réouverture. Même lorsque
la comparaison réussit, `deployment_authorized=false` et
`closure_authorized=false` jusqu'aux réceptions humaines.
**CODED** (#526 fusionnée) ; **TESTED/DEPLOYED/ACCEPTED NOT_RUN** pour la réception complète.

### REUSE-01 — extraction des contrôles de preuves et inventaire OSS (12/12)

**Owner FastAPI** : fonctions de lecture de rapports privés crypto et SARIF
unifiées dans `nabla/api/private_evidence_file.py`, sans changer les
contrats HTTP ni ajouter de runtime. Renforcement crypto volontaire :
mode `0600` strict, parent canonique non inscriptible par groupe/monde,
hardlink rejeté, JSON strict (clés dupliquées et non-finis), contrôle
inode/métadonnées avant et après lecture. SAST garde la règle mtime 48h ;
crypto garde son `generated_at` 24h. Tests ciblés ajoutés.
Décisions réutilisation et alternatives reconnues :
[carte des briques OSS](security/open-source-reuse-map.md).

**Priorité locale inchangée H05 → H17** ; ce refactoring H13 n'implique
aucune admission ni mutation en production. **Owner Compose** :
vérifier le mode 0600 / UID des rapports déjà produits, l'isolation du
montage et la publication atomique. Si l'ancien producteur crypto
livre un fichier 0640, le lire devra retourner `UNVERIFIED` plutôt
qu'affaiblir les permissions ; corriger le producteur et tester sur
clone avant activation. **Owner FastAPI** : L1 ciblé,
`tests/unit/test_private_evidence_file.py`,
`tests/unit/test_crypto_evidence.py`,
`tests/unit/test_sast_evidence.py`, `tests/unit/test_sast_preflight.py`
puis CI L2/L3 au SHA exact, HTTP OWNER/SERVICE. **Owner DefectDojo** :
preuves authentifiées et cycle de vie indépendants.
**CODED** (#527 fusionnée) ; **TESTED en vrai checkout / DEPLOYED /
ACCEPTED : NOT_RUN** avant réception mesurée.

## Historique F04 — gates et DAST avant #524/#525

| **F04 / H13 · F10** — FastAPI (CI/DAST), Compose/Cloudflare (accès) | **Faire converger les gates de sécurité, sans contournement**. [#483](https://github.com/AlbanAndrieu/fastapi-sample/issues/483) : ancien Trivy 17 HIGH/1 MEDIUM ; lock actuel `tar@8.0.5`, npm embarque `tar@7.5.19` (scan `NOT_RUN`). ZAP TrueNAS 09/12 ([run 48166992086](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/48166992086)) : Web vert, OpenAPI 40018/10023 = `/test/login` en 500 (`await` sur `Session` sync), corrigé par `fix/login-sync-session-20261209` ; attribution ZAP/Nuclei #519 fusionnée. **Résiduels** : `passlib`×`bcrypt` 5 (`xfail`), `/auth/register` sans moteur async, 500 `/notes/add` `/events`. | Corriger les consommateurs de `tar@7` avec lockfile régénéré et tests de compatibilité Node/npm/Vercel ; ne pas remplacer aveuglément par v8 et ne pas supprimer Trivy. Pour ZAP (Access OK), relancer sur master après fusion : 40018 absent, 10023 trié. Prouver `GitGuardian Security Checks`, tests Python et DAST sur le **SHA exact** ; conserver le statut bloquant tant qu'une étape est refusée ou non exécutée. |

## H13 / F10 — CLI commune et convergence approuvées le 13/12/2026

P0 : adopter la [CLI offline Compose #603](https://github.com/AlbanAndrieu/nabla-compose/pull/603) comme autorité HTTP, SARIF et validation d'import, épingler une révision durable et recevoir le contrat avant fusion. Premier consommateur : ZAP Cloud valide les deux réponses via le CLI partagé en mode 2xx ; conserver les contrôles du contenu et TrueNAS Access. Étendre au scanner local et aux profils authentifiés après provision du bundle, sans recopier la logique. CodeQL, Semgrep, BetterLeaks, Trivy et CycloneDX conservés ; OpenGrep pilote sans double scan. SARIF OASIS 2.1.0 expurgé lorsque supporté et rapports natifs pour parseurs spécialisés. Un seul collecteur et importeur Compose, puis retrait de `import_defectdojo.py` après équivalence des profils natifs, TLS/RBAC, reçus et appelants. FastAPI expose uniquement la projection agrégée, les ACL et états de fraîcheur, pas une API de validation de rapports bruts. Recette inter-dépôts : 38 vecteurs, schéma épinglé, import/réimport et non-duplication, échec/absence/incomplet distincts. L2/L3 et runtime NOT_RUN ; aucune activation ni modification d'ordre H17/H05/H13.

## H13 — retour workstation et découplage Prowler (13/12/2026)

- Compose #603 fusionnée (`60862754`), CLI et schéma OASIS épinglé testés sur workstation : 24 tests / 130 sous-tests et 152 tests / 162 sous-tests CTEM. Pins durables à conserver. CodeQL Alban Default Setup confirmé, aucun deuxième workflow.
- Extraction sans changement de sémantique de `validate_prowler` et de la borne de rapport dans `scripts/security/report_contract.py`. Le producteur `run_prowler_github.py` ne dépend plus de `import_defectdojo.py` ; l'importeur conserve son interface et utilise la même fonction. **Étape transitoire** avant migration de ce contrat natif vers la CLI Compose, puis remplacement des autres appelants/profils et réception TLS/RBAC/reçus. Ne pas supprimer l'importeur avant ces preuves.
- Incident F04 : [run 49143503567](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/49143503567), artefact expurgé `zap-api-truenas` (ID 16687929668) récupéré. TrueNAS root/API passent, OpenAPI `scanExitCode=1`, `reportState=sanitized`. Règle bloquante 10023 : risk 1, confidence 2, 5 instances ; 40018 non observée dans cet artefact ; 3 règles MEDIUM 10055/10038/90003. Aucun détail URL disponible ; ne pas déduire la route ou une cause applicative précise de ces compteurs. Examiner logs privés et reproductions TestClient pour identifier réponses 5xx/debug ; ne pas changer 10023 FAIL ni lancer de scan sans décision. Recette : cas négatifs ciblés sur SHA déployé, ZAP OpenAPI réussi, puis gates master. Aucun import, scan ou déploiement dans cette passe.
