# Proposition — Durcissement RoutePolicy et qualité CI — P2/Atlas L3

## Why

Les protections JWT/ASGI/MCP et contrôles mypy, intégrations Postgres/Redis, contrat public-topology ne possèdent pas tous les reçus requis.

## What Changes

Décrire les portes d'authentification, les tests d'intégration réels et une stratégie de refactoring fondée sur des mesures.

## Capabilities

### New Capabilities

- `routepolicy-ci-quality-evidence` : Contrat de Durcissement RoutePolicy et qualité CI — P2/Atlas L3.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; conserver le code fusionné existant.

## Impact

Propriétaires : FastAPI : RoutePolicy, tests et CI ; Compose : contrat partagé public-topology et images Postgres/Redis temporaires.

Dépendances : Identité H16, règles GitHub CI et aucun bypass d'authentification ou de scanner.

Références : `AGENTS.md`, `docs/engineering-roadmap.md`.
