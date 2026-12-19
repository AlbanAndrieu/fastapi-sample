## ADDED Requirements

### Requirement: Refus cohérents sur toutes les entrées

RoutePolicy SHALL refuser des signatures, audiences, issuers et scopes non conformes sur HTTP, MCP, WebSocket et A2A.

#### Scenario: JWKS indisponible

- **WHEN** la vérification de signature ne peut être achevée
- **THEN** les routes privilégiées refusent sans fallback permissif.

### Requirement: Gate L3 réellement exécutée

La CI SHALL distinguer PASSED, FAILED, SKIPPED et NOT_RUN sur mypy et tests d'intégration Postgres/Redis.

#### Scenario: Intégration sautée

- **WHEN** une condition CI désactive Redis ou PostgreSQL
- **THEN** aucune preuve de passage L3 n'est déclarée.

### Requirement: Contrat de topologie partagé

FastAPI SHALL vérifier /api/public-topology contre le contrat versionné Compose sans inventer des relations hôte/service.

#### Scenario: Identité absente

- **WHEN** une relation déclarée n'existe pas dans le catalogue V2
- **THEN** la réponse conserve UNKNOWN et les tests échouent sur une attribution fictive.
