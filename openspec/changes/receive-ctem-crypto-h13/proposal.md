# Proposition — Réception CTEM/SAST/DAST et crypto — H13/F10

## Why

Les projections et SARIF sont codés, mais montages privés, scans natifs et réimports DefectDojo ne sont pas reçus.

## What Changes

Recevoir des constats indépendants, droits de lecture, preuves TLS/SSH/PQC et cycle de vulnérabilité.

## Capabilities

### New Capabilities

- `ctem-native-evidence-acceptance` : Contrat testable de Réception CTEM/SAST/DAST et crypto — H13/F10.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; les changements de code déjà fusionnés restent intacts.

## Impact

Propriétaires : Compose collecte, FastAPI projette, DefectDojo suit, OWNER réceptionne.

Dépendances : Sources et SHA H17/H05 cohérents ; ressources de test autorisées, UID et montages privés.

Références : `docs/runbooks/sast-evidence-rollout.md`, `docs/h13-sast-pilot.md`.
