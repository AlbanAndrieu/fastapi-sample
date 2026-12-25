# Conception — Intégrations et pass-triage commun — F15/F17/F18/PT-01

## Responsabilités et dépendances

FastAPI supervise ses routes ; Compose sécurise secrets/MCP ; OpenClaw possède le moteur de pass-triage.

Règles AGENTS.md, identité Keycloak, L1/L2/L3 et GitHub App dont scopes vérifiés.

## Décisions

1. Comparer les reçus produits par CLI natif et moteur commun sur le même SHA, les mêmes checks requis et la même décision.
2. Vérifier séparément les droits minimaux des connecteurs et leur budget/token avant activation.

## Sécurité et non-objectifs

Aucune exécution autonome ou accès LAN implicite avant parité ; aucun token exposé dans logs.

Les tâches ne remplacent pas la preuve CODED/TESTED/DEPLOYED/ACCEPTED par SHA, image, environnement, date, refus et rollback.

## Retour arrière

Conserver les anciennes routes et outils jusqu'à réception indépendante, puis désactiver uniquement le nouveau comportement après décision OWNER. Aucun déploiement implicite.

## Déclinaison PT-01/R2 — contrat consommateur

La parité PT-01 inclut les garanties natives livrées par #660 : files, Ready lecture seule, réserve de 240 s et reçu. Réutiliser `scripts/agent_plugins/fastapi_roadmap.py`, les fixtures de `scripts/agent-pass-triage.py` et le reçu natif `scripts/agent_pass_receipt.py` comme oracle temporaire, sans nouveau scheduler ni registre de claims. H17, H05 et H13 gardent leurs priorités ; les lignes RUNTIME_WAIT ne sont pas livrables sans accès. HP-07 et DAST sont des tâches CODE indentées. Comparer les routes, exclusions Ready/réservations, gates exact SHA et résultats maintenance/livraison/NOT_RUN. L1 utilise notamment `just test-local-first` pour agent/roadmap ; L2/L3 restent natifs. Budget de 1 440 s, réserve 240 s. Seul OpenClaw choisit le modèle.

Le [contrat canonique](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/openspec/changes/complete-factory-pass-triage/design.md) définit les files maintenance/livraison, les routes et reçus. Parité sur fixtures avant intégration du protocole ; les tâches dépendantes restent en attente jusqu'au contrat commun revu. Sans accès, aucun SSH, aucune demande à l'opérateur et aucune fermeture de recette. Ne retirer les chemins natifs qu'après preuve PT-01.
