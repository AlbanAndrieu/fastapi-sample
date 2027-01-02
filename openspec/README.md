# OpenSpec — mode d'emploi du dépôt

Le CLI est épinglé à **2.4.1** dans `tooling/package-lock.json`. Node.js
22.20+ (Node 24 recommandé, conformément au toolchain Nabla). Les commandes
s'exécutent depuis la racine du checkout isolé, sans installation globale :

```bash
npm ci --prefix openspec/tooling --ignore-scripts --no-audit --no-fund
export OPENSPEC_TELEMETRY=0
./openspec/tooling/node_modules/.bin/openspec --version
./openspec/tooling/node_modules/.bin/openspec init --tools none --scope project --no-animation
./openspec/tooling/node_modules/.bin/openspec list
./openspec/tooling/node_modules/.bin/openspec validate --all --strict
```

`init` conserve le config existant ; aucune installation de skills globaux.
Les agents suivent `AGENTS.md` et les skills déjà revus. Ne pas exécuter
`archive` tant que les tâches et la preuve de réception du changement ne
sont pas terminées. Une spec dans `changes/` est une cible, non l'état
déployé. Les specs acceptées rejoignent `specs/` lors de l'archivage revu.
Les specs de base de `specs/` décrivent un comportement déjà fusionné et
couvert par les tests qu'elles citent : `TESTED`, jamais `DEPLOYED` ni
`ACCEPTED` ; un test d'intégration sauté n'en est pas une preuve.

Les roadmaps restent les index des priorités, identifiants historiques,
responsabilités, blocages et reçus. Pour tous les lots migrés,
`changes/<id>/tasks.md` est le seul backlog détaillé ; conserver les IDs
TP/HP/W15/AISEC/A9 et les preuves historiques sans recréer de tâches.
Écrire les propositions, décisions et scénarios en français ; seuls les
mots clés syntaxiques OpenSpec restent en anglais. Le CLI valide la
structure, pas la sécurité ni la réalité du runtime.

Aucune modification de service, d'identité, de réseau, d'OS ou activation
issue de cette initialisation. Appliquer les gates locales et les PR Draft.

## Correspondance des chantiers restants — 19 décembre 2026

La [roadmap FastAPI](../docs/engineering-roadmap.md) demeure la source de vérité pour l'ordre, les preuves reçues et les statuts. Les changements ci-dessous sont **ouverts**, documentent des résidus exécutables et ne valent jamais `ACCEPTED` par leur simple présence.

| Porte ou lot | Changement OpenSpec | Responsable principal |
| --- | --- | --- |
| H17/F11 — Catalogue V2 et REL-01 (Release/LTS/FreshRSS/OpenCVE/bots) | [receive-catalog-v2-h17](changes/receive-catalog-v2-h17/tasks.md) | FastAPI / Compose / Site |
| H05/F03/F09 — Résidus après ACCEPTED | [close-relay-residuals-h05](changes/close-relay-residuals-h05/tasks.md) | FastAPI / Compose |
| H05/H17 — Relay inverse Cloud → TrueNAS | [add-cloud-external-status-relay](changes/add-cloud-external-status-relay/tasks.md) | FastAPI / Compose |
| EXT-01 — assurance fournisseurs externes | [add-external-provider-assurance](changes/add-external-provider-assurance/tasks.md) | FastAPI / Compose |
| H13/F10 — CTEM, SAST/DAST, crypto | [receive-ctem-crypto-h13](changes/receive-ctem-crypto-h13/tasks.md) | FastAPI / Compose / DefectDojo |
| H13/F10 — profils DAST bordure/application | [add-dast-scan-profiles](changes/add-dast-scan-profiles/tasks.md) | FastAPI / Compose / workstation |
| H10/RUN-01 — TrueNAS/Gatus | [accept-truenas-profiles-h10](changes/accept-truenas-profiles-h10/tasks.md) | Compose ; FastAPI UI |
| H16 — ESO et Keycloak | [verify-keycloak-eso-h16](changes/verify-keycloak-eso-h16/tasks.md) | Compose ; FastAPI auth |
| H04 — Isolation Deception | [prove-deception-isolation-h04](changes/prove-deception-isolation-h04/tasks.md) ; [projection privée](changes/add-deception-evidence-projection/tasks.md) | Compose ; FastAPI reçus |
| H19 → H18 — HAOS / IoT | [verify-haos-iot-h19-h18](changes/verify-haos-iot-h19-h18/tasks.md) | Compose/HAOS |
| F01/F06, F02/F08, H14/F07 — UI/mesures | [verify-ui-runtime-observability-p1](changes/verify-ui-runtime-observability-p1/tasks.md) | FastAPI / Compose |
| UI-NAV-01 — Navigation burger et profil (F01/F06/H16) | [add-shared-navigation-profile](changes/add-shared-navigation-profile/tasks.md) | FastAPI |
| H21/F16 — FreshRSS/LLM | [verify-freshrss-publishing-h21](changes/verify-freshrss-publishing-h21/tasks.md) | Compose / FastAPI |
| CB-01/05/07 — Nabla CyberBench (P0/P1/P2) | [add-cyberbench](changes/add-cyberbench/tasks.md) | FastAPI ; Compose/Workstation/Site/OpenClaw consommateurs |
| AISEC-01/02/03 — Benchmark | [evaluate-model-security-aisec](changes/evaluate-model-security-aisec/tasks.md) ; [canaris MCP existants](changes/add-mcp-deception-controls/tasks.md) | FastAPI / Compose |
| F15/F17/F18, PT-01 — Factory, intégrations | [verify-integrations-agent-parity-p1](changes/verify-integrations-agent-parity-p1/tasks.md) | FastAPI / OpenClaw |
| P2 — RoutePolicy/CI/contrat de topologie | [harden-routepolicy-ci-p2](changes/harden-routepolicy-ci-p2/tasks.md) | FastAPI / Compose |
| WEBMCP-01 — Outils WebMCP publics (P2) | [add-webmcp-public-tools](changes/add-webmcp-public-tools/tasks.md) | FastAPI |

**Étiquettes des tâches (24/12)** : `[CODE]` immédiatement après le numéro =
livrable testable hors ligne, même sous une tâche parent de réception ; `[OWNER]`
ou sans étiquette = décision réservée ou recette runtime, non imposée aux passes.
L'index fixe l'ordre de sélection ; un `[CODE]` doit être indépendant du LAN, d'un
secret et de toute action du propriétaire. Ne pas étiqueter un lot `BLOCKED`.
La passe de livraison prend la première `[CODE]` ouverte, libre et non déjà tentée ; la maintenance CI est une file distincte et ne compte pas comme livraison. Si aucune tâche libre,
`IMPROVEMENT` (défaut reproductible ou mesure ; sinon aucun changement). Les recettes
`NOT_RUN` restent dans leurs tâches et ne sont ni reproposées ni dupliquées en fiches.
Aucune sollicitation du propriétaire ni relance SSH/LAN ; une preuve reçue ultérieurement
par une voie autorisée pourra être rapprochée sans modifier ces règles.

**Ordre global conservé** : H17 → H05 (résidu d'une porte déjà acceptée) → H13 → H10 → H16 → H04 → H19 → H18 ; H10 conditionne H04/H16, H19 précède H18. P1/P2 sont des lots conditionnels, jamais une autorisation d'activation. IPv6 Freebox/R7000, médias et upgrades non indispensables restent différés dans Compose, sans nouvelle spec active ici.

## DAST agentique — décision du 20/12/2026

DAST-01/04/05 : [tâches OpenSpec](changes/add-agentic-dast-orchestration/tasks.md). Préparation documentaire, runtime NOT_RUN. Extension H13/AISEC, PentAGI conditionné à H10/H04; ordre global inchangé. Ne pas rejouer les acquis ni dupliquer les tâches existantes. Strix prioritaire, ZAP/Nuclei conservés. Référence transverse : [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/docs/agentic-dast-openspec/docs/roadmap-portfolio.md).

### Routage PT-01/R2

Le pilote commun applique `pass-routing/v1` : `[CODE]` (et `[hors-ligne]` historique)
livraison ; `[DOC] [PATHS:docs/fichier.md]` entretien documentaire à périmètre
explicite ; `[FORMAT] [PATHS:docs/fichier.md]` formatage CPU borné.
Les dépendances internes `[AFTER:1.2]` précèdent `[PATHS:...]`.
Une recette sans label, `[OWNER]` ou une tâche non indépendante reste hors file.
Ne pas reclassifier une preuve runtime en documentation. Une file sans tâche
admissible donne IDLE ; aucun modèle ni fallback générique. Référence unique :
[contrat OpenClaw](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/openspec/changes/complete-factory-pass-triage/design.md).
