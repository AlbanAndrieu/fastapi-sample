# DefectDojo — contrats des rapports fastapi-sample

**Décision 2026-10-19 : supprimer l'exporteur spécifique Trivy.**
Le collecteur GitHub Actions est **unique dans nabla-compose** ; ce dépôt
produit les rapports natifs des scanners et le reçu privé
`scan-receipt.json` avec leurs empreintes SHA-256. Aucun filtrage
ou format de rapport spécifique à DefectDojo n'est requis côté application.

## Producteur

- `scripts/security/run_security_scans.py` produit `trivy.json`,
  `sbom.cdx.json`, les résultats Betterleaks et, sur `master`, les
  rapports complémentaires Semgrep/licences/DAST autorisés.
- Option `--sarif` : `trivy.sarif` est converti depuis le même rapport
  natif, **sans second scan**. Les fichiers restent privés et ne sont
  pas des artefacts GitHub publics par défaut.
- Betterleaks et Trivy CRITICAL/secrets demeurent **bloquants** pour les
  gates de sécurité PR. Ne pas déclarer un scan non exécuté PASS.
- SARIF CodeQL est lisible par le parseur `CodeQL Scan` de DefectDojo ;
  le parseur générique SARIF exige une politique spécifique. Eviter les
  doublons natif + SARIF dans deux Tests d'un même Engagement.

## Consommateur partagé (nabla-compose)

Le même `scripts/security/poll-defectdojo-gh-artifacts.py` peut collecter
les artefacts existants de dépôts allowlistés, **sans nouveau collecteur**
ni Cron par dépôt. Il doit valider la provenance GitHub du workflow,
`master`, le commit SHA, un inventaire ZIP explicite et les tailles
avant de déposer un rapport dans sa boîte privée.
Le transport GitHub est facultatif ; aucun nouveau workflow coûteux
n'est lancé pour DefectDojo par ce contrat.

**Règle de confidentialité :** aucun artefact brut contenant des
secrets, cookies, captures HTTP d'administration, PII ou données
opérationnelles internes ne doit être envoyé à GitHub. Dans ce cas,
l'importeur LAN `scripts/security/import_defectdojo.py` conserve les
rapports complets via HTTPS/SNI vérifié et jeton non-admin,
après reçu `master/complete` et empreinte approuvée.
Il refuse les preuves de secrets Trivy, sans transformer ou réécrire
le rapport accepté. L'absence de filtrage n'autorise pas la publication
incontrôlée de données sensibles.

## Acceptation encore nécessaire

- Lier les noms réels des workflows/artefacts et leurs sorties natives
  au collecteur existant, sans le faux workflow
  `DefectDojo Trivy Handoff (FastAPI)` ni le ZIP filtré antérieur.
- Vérifier une collecte depuis TrueNAS sur un run `master` réellement
  réussi ; toute absence d'artefact doit produire `NOT_OBSERVED`.
- Confirmer ACL LAN seules pour `defectdojo.int.albandrieu.com`,
  TLS origine, absence de NAT/Cloudflare public et test RBAC négatif
  sur un autre Product/Engagement.
- Import API accepté != traitement Celery ni déduplication prouvée ;
  vérifier ces étapes séparément avant activation automatique.

Le runtime DefectDojo, son GitHub App et sa Cron sont gérés uniquement
dans `nabla-compose`; ce document décrit l'interface applicative.

## Complément F10 — 19/11/2026

Le workflow Docker CI fournit uniquement le rapport natif **image**, non le scan du dépôt. La publication JSON et SARIF est conditionnée à la validation préalable du rapport (structure Trivy v2, limites du collecteur, absence de preuves de secrets/configuration). Les avis sans correctif et toutes les sévérités sont conservés pour triage ; aucune publication si le contrôle échoue. Les résultats complets du dépôt restent sur LAN et ne doivent pas être fusionnés dans le même Test que l'image.

Les résumés numériques ZAP TrueNAS ne sont pas des rapports ZAP natifs : ne pas les faire passer pour `Zed Attack Proxy`. Pour les rapports authentifiés, utiliser un scan et une ingestion LAN sans transfert brut sur GitHub, après revue des méthodes OpenAPI et autorisations. Prowler GitHub reste un pilote à valider (version/provider, périmètre repo, permissions et parseur installé). Aucun nouveau Cron ni accès public DefectDojo. Réception en conditions réelles : NOT_RUN.

## H13 / SAST-01 — pilote Opengrep SARIF privé (08/12)

[contrat commun SARIF / pilote Compose #559](https://github.com/AlbanAndrieu/nabla-compose/pull/559) : exécuter le CLI mutualisé de Compose depuis un clone jetable et un corpus local vérifié. Rapport `opengrep.sarif` et `sast-receipt.json` privés, distincts du reçu Trivy existant ; ne pas créer de collecteur ni télécharger les règles implicitement. La comparaison émet `not_observed`, jamais `resolved`. Le parser générique SARIF et la fermeture restent interdits jusqu'à réception explicite. Maintenir CodeQL/Semgrep et tous les gates actuels; ne déduire aucune baisse du backlog depuis un rapport incomplet. NOT_RUN.

Le rapport dérivé `baseline.sarif` de Compose respecte le schéma OASIS
[épinglé](https://github.com/oasis-tcs/sarif-spec/blob/1742a253eb654bf8a4ed7c60eaef7412b2c23553/sarif-2.1/schema/sarif-schema-2.1.0.json)
et contient `new/unchanged/updated/absent`; il ne représente **pas** un scan
complet. Jamais de reimport de ce rapport ni de fermeture depuis cette
projection; seul le rapport natif complet, validé, associé au Test stable
et réceptionné peut alimenter DefectDojo. Le test d'acceptation doit
confirmer import/réimport et réouverture sans doublon, avec empreintes,
règles, branche, SHA du rapport et provenance contrôlés. Les fixes de règle
SARIF ou IA restent des candidats jusqu'aux tests indépendants et au scan
post-merge. NOT_RUN.

### Projection de preuve SARIF — FastAPI #518

Un lecteur sans accès réseau (`nabla/api/sast_evidence.py`) n'accepte **que**
le `baseline.sarif` dérivé par Compose #559, sous la forme exacte
`Nabla SARIF baseline`, avec `derivedOnly=true` et
`closureAuthorized=false`. Source facultative fixe :
`/run/nabla-ctem/sast-baseline.sarif`. Le montage doit être en lecture
seule, appartenir à root ou à l'UID du processus, mode 0600, avec
répertoire parent non modifiable par groupe/autres. Ne pas monter les
rapports SARIF natifs ou les preuves contenant du code à cet emplacement.

La route `GET /api/homelab/sast-evidence` est masquée d'OpenAPI, refuse
un appel sans session OWNER (403), et retourne des en-têtes privés
`no-store`. Aucun SERVICE/public, aucun code, URI, fingerprint,
suggestion de correctif, JWT, détail de finding ni donnée secrète
n'est exposé. Le lecteur impose une taille maximale de 2 Mio,
10 000 résultats maximum, le dépôt attendu, la version du protocole et
les empreintes de forme SHA valides ; il déduplique les identités avant
de compter `new/unchanged/updated/absent`. `absent` devient
`not_observed`, **jamais** `resolved` ou un MTTR. Aucun état de remédiation
DefectDojo n'est déduit.

En absence de montage : `NOT_RUN`; entrée non conforme : `UNVERIFIED`;
entrée conforme au profil dérivé : `OBSERVATION_ONLY`, mais
`freshness/coverage/provenance` demeurent `UNVERIFIED/false` faute
d'attestation externe. `import_authorized` et `closure_authorized` sont
toujours `false`. Le calcul d'empreinte du fichier ne prouve pas sa
provenance. Une validation complète du schéma officiel et des preuves
d'exécution Compose restent indispensables avant confiance opérationnelle.

Recette requise sur workstation isolée : tests de projection, TestClient
403 anonyme/200 OWNER avec et sans montage, lien SHA/source Compose,
taille et permissions, absence de fuite et refus après révocation.
Ni import, ni fermeture, ni déploiement réalisés. **L2/L3 et runtime NOT_RUN.**


### Vue CTEM agrégée

`GET /api/homelab/ctem-evidence` réunit en lecture seule les
projections privées (`sast`, `sast_reimport` et `crypto`) sous session OWNER, masquée
d'OpenAPI, 403 sans session, no-store. Chaque section conserve son état
indépendamment : aucun score unique, aucun PASS global, aucun scan ni
import. Les compteurs SAST `counts_by_level` ventilent les quatre états
par niveau SARIF (none/note/warning/error, **pas** CVSS ou sévérité
DefectDojo) ; `before_revision` et `after_revision` indiquent les SHA
déclarés, non attestés. Les entrées JSON avec clés dupliquées et
propriétés inattendues sont refusées. Les compteurs restent null si la
preuve manque. Le statut global `EVIDENCE_ONLY` n'est pas une
certification et la clôture reste interdite.
Les autres routes restent distinctes : `/sickz` politique d'exposition ;
`/v1/mcp/ops/model-security/check` régressions IA préapprouvées (clé
d'évaluation et mode homelab requis) ; `/api/health-board` santé.
Pas d'exposition SERVICE/publique, ni modification du catalogue ; SCA,
DAST, DefectDojo et cycle de vie restent à intégrer après réception.

Le champ optionnel `sast_reimport` projette le reçu Compose
`nabla-sast-reimport-v1` depuis `/run/nabla-ctem/sast-reimport.json`
(montage lecture seule, 0600, max 8 Kio). Même opt-in
`HOMELAB_SAST_EVIDENCE_ENABLED=true` et garde mtime 48 h que la baseline;
le mtime ne prouve pas la fraîcheur du scan. Aucun nouveau collecteur.
Le reçu est strictement allowlisté, sans source ni IDs individuels de
findings; les compteurs d'actions du Test Import sont indépendants
de ceux de la baseline (ne pas les additionner). La projection
`PROCESSED_OBSERVED_UNVERIFIED` ne prouve ni provenance ni fraîcheur.
`RECONCILE_REQUIRED` interdit le retry; `POLICY_VIOLATION_REVIEW_REQUIRED`
signale une anomalie de clôture/paramétrage. `closed` désigne une action
observée, jamais une résolution validée. Pas de MTTR, score ni changement
d'état. Reçu absent : NOT_RUN, compteurs null; invalide : UNVERIFIED.
Le montage et le rapprochement avec le vrai Test restent NOT_RUN.

## Cadence des scans et rapport ZAP importable — 20/12/2026

Décision du propriétaire du 20/12/2026, alignée sur Site Alban et le
collecteur nabla-compose (05:50 UTC) :

- **Trivy SCA** (`Docker CI`) : cron quotidien `0 3 * * *` ; l'artefact
  `defectdojo-fastapi-trivy-<sha>` (unique membre `trivy-results.json`,
  rétention 3 jours) est produit sur chaque run `schedule`/`workflow_dispatch`
  de `master`. La publication d'image (GHCR/Docker Hub) reste limitée au cron
  hebdomadaire `0 6 * * 3` via `github.event.schedule`.
- **ZAP** (`OWASP ZAP Web and API`) : un seul cron hebdomadaire `0 4 * * 1`
  couvrant TrueNAS (via Cloudflare Access) et FastAPI Cloud ; l'appel
  post-merge de `Master red remediation` reste événementiel. Rétention 7 jours.
- Le job `defectdojo_report` agrège les parties minimisées
  (`zap-fastapi-part-truenas`, `zap-fastapi-part-cloud`) et publie
  `zap-fastapi-report-<run_id>`, unique membre `report_json.json` au profil
  partagé `{"site": [{"@name": "https://<hôte>", "alerts": [{"pluginid",
  "riskcode": "3", "alert": "ZAP passive rule <id>"}]}]}` : une entrée par
  origine autorisée, alertes HIGH seulement, sans URL, instance, preuve,
  requête/réponse, cookie ni en-tête. Minimiseur :
  `scripts/security/zap_minimize.py` (copie de `validate_minimized` du contrat
  nabla-compose `scripts/security/zap_report_contract.py`) ; toute partie non
  canonique fait échouer la fusion et rien n'est téléversé.
- Une origine absente du rapport signifie « non scannée » (préflight refusé ou
  scan sauté), jamais « corrigée ». Collecte réelle sur TrueNAS : NOT_RUN.

### Garde de couverture externe ZAP — H13 (30/12/2026)

Le ZIP collecteur historique conserve son unique membre `report_json.json`
et le format canonique. Le job exige les deux politiques ZAP vertes ainsi
que les cinq parties attendues et leurs reçus, chacun lié à sa surface, à
son origine, à son profil externe, à la tentative GitHub, au SHA et au hash
SHA-256 de la partie. Le moindre manque, 429 observé, mélange de cibles ou
reçu d'une autre tentative interdit la publication du ZIP. Les parties
expurgées restent disponibles séparément pour triage. Une relance partielle
avec des reçus d'une autre tentative est refusée : relancer tout le workflow.
Le résumé `report_received` n'atteste pas une couverture exhaustive ; aucune
clôture n'est autorisée. Le collecteur Compose conserve le même contrat et
les réceptions d'engagement distinct par profil et de réimport restent
NOT_RUN. Aucun scan synthétique interne n'est publié dans ce flux.
