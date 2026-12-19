# Proposition — Résidus du relais TrueNAS/Cloud — H05/F03/F09

## Why

H05 est ACCEPTED le 18/12 sur la fidélité 109/109 ; un raté de stockage/relai et une activation opt-in restent ouverts.

## What Changes

Qualifier seulement les défauts restants, sans rouvrir le préflight déjà accepté.

## Capabilities

### New Capabilities

- `truenas-relay-residual-evidence` : Contrat testable de Résidus du relais TrueNAS/Cloud — H05/F03/F09.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; les changements de code déjà fusionnés restent intacts.

## Impact

Propriétaires : FastAPI journalise ; Compose contrôle le drapeau ; OWNER décide l'activation.

Dépendances : Preuve 109/109 conservée ; SHA/image Cloud compatibles et catalogRevision identique.

Références : `docs/runbooks/cloud-probe-evidence-coverage.md`.
