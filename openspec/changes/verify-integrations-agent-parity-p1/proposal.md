# Proposition — Intégrations et pass-triage commun — F15/F17/F18/PT-01

## Why

Les connecteurs et le moteur pass-triage sont codés partiellement ; scopes et parité des reçus ne sont pas prouvés en environnement réel.

## What Changes

Recetter les rôles MCP/GitHub App, Slack/Apprise, les budgets et l'équivalence de la factory commune.

## Capabilities

### New Capabilities

- `integrations-agent-parity-acceptance` : Contrat de Intégrations et pass-triage commun — F15/F17/F18/PT-01.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; conserver le code fusionné existant.

## Impact

Propriétaires : FastAPI supervise ses routes ; Compose sécurise secrets/MCP ; OpenClaw possède le moteur de pass-triage.

Dépendances : Règles AGENTS.md, identité Keycloak, L1/L2/L3 et GitHub App dont scopes vérifiés.

Références : `AGENTS.md`, `docs/engineering-roadmap.md`.
