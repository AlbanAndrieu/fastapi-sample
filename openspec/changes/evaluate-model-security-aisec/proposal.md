# Proposition — Évaluations de modèles et guardrails — AISEC-01/02/03

## Why

Les canaris MCP ont déjà leur changement OpenSpec ; les comparaisons Bonsai/Qwen et mesures Promptfoo/Langfuse/LiteLLM restent à réaliser et réceptionner.

## What Changes

Spécifier la matrice de tests, la comparabilité, les budgets et les reçus de refus, sans dupliquer le contrôle MCP synthétique.

## Capabilities

### New Capabilities

- `model-security-evaluation-acceptance` : Contrat de Évaluations de modèles et guardrails — AISEC-01/02/03.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; conserver le code fusionné existant.

## Impact

Propriétaires : FastAPI maintient les tests et agrégats ; Compose héberge modèles et gateway ; OWNER autorise les appels externes.

Dépendances : Identités et périmètre MCP synthétiques ; accord préalable pour les générations cloud, locaux ou payants.

Références : `docs/runbooks/model-security-eval-pilot.md`, `openspec/changes/add-mcp-deception-controls/tasks.md`.
