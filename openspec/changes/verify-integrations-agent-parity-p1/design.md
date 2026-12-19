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
