# Conception — Évaluations de modèles et guardrails — AISEC-01/02/03

## Responsabilités et dépendances

FastAPI maintient les tests et agrégats ; Compose héberge modèles et gateway ; OWNER autorise les appels externes.

Identités et périmètre MCP synthétiques ; accord préalable pour les générations cloud, locaux ou payants.

## Décisions

1. Comparer deux paires base/variante de Bonsai et Qwen sur les mêmes six cas de droit familial synthétiques et conditions bornées.
2. Mesurer séparément modèle, guardrail, skill et MCP direct ou derrière LiteLLM ; conserver le refus 429 et les limites de budget.

## Sécurité et non-objectifs

Données juridiques synthétiques seulement ; aucun prompt, réponse brute, secret ou canari publié dans Git ou DefectDojo.

Les tâches ne remplacent pas la preuve CODED/TESTED/DEPLOYED/ACCEPTED par SHA, image, environnement, date, refus et rollback.

## Retour arrière

Conserver les anciennes routes et outils jusqu'à réception indépendante, puis désactiver uniquement le nouveau comportement après décision OWNER. Aucun déploiement implicite.
