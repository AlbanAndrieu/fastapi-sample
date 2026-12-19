# Proposition — UI OWNER, reprise et observabilité — RUN-01/F01/F06/F02/F08/H14/F07

## Why

La vue RUN-01 API dispose d'un reçu et les correctifs UI sont codés, mais la recette navigateur et les mesures de performance réelles sont absentes.

## What Changes

Mesurer et recetter la page publique et l'UI OWNER après réveil, sans activer de sondes coûteuses.

## Capabilities

### New Capabilities

- `ui-runtime-observability-acceptance` : Contrat de UI OWNER, reprise et observabilité — RUN-01/F01/F06/F02/F08/H14/F07.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; conserver le code fusionné existant.

## Impact

Propriétaires : FastAPI détient l'UI et la projection ; Compose détient Prometheus, hôtes et métriques ZFS.

Dépendances : Accès navigateur OWNER Keycloak et vues publiques Cloud/TrueNAS autorisées.

Références : `docs/runbooks/home-operations-transition.md`.
