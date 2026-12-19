# Proposition — Profils TrueNAS et états Running — H10/RUN-01

## Why

L'aperçu OWNER et la sémantique Running sont codés mais les scénarios TP-06/TP-07, l'appId Gatus et l'UI n'ont pas tous été reçus.

## What Changes

Recetter les profils et le mapping des Apps sans mutation implicite.

## Capabilities

### New Capabilities

- `truenas-profile-running-evidence` : Contrat testable de Profils TrueNAS et états Running — H10/RUN-01.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; les changements de code déjà fusionnés restent intacts.

## Impact

Propriétaires : Compose détient profils et appId, TrueNAS fournit app.query, FastAPI projette en OWNER.

Dépendances : Inventaire Apps/VM/crons/ZFS, images réelles et session OWNER autorisée.

Références : `docs/runbooks/home-operations-transition.md`.
