# Proposition — Isolation du Deception Lab — H04

## Why

Les primitives MCP synthétiques et la projection des reçus HP-07/TP-08 sont déjà spécifiées ; les preuves de confinement H04 restent bloquées.

## What Changes

Formaliser uniquement les preuves de profil, d'egress, de séparation de données et de reprise, sans dupliquer AISEC.

## Capabilities

### New Capabilities

- `deception-profile-isolation-evidence` : Contrat testable de Isolation du Deception Lab — H04.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; les changements de code déjà fusionnés restent intacts.

## Impact

Propriétaires : Compose est responsable du confinement ; FastAPI fournit les vues privées assainies ; OWNER réceptionne.

Dépendances : H10 et contrôle d'identité H16 reçus ; simulation bénigne uniquement.

Références : `openspec/changes/add-mcp-deception-controls/tasks.md`, `openspec/changes/add-deception-evidence-projection/tasks.md`.
