## ADDED Requirements

### Requirement: Scopes indépendants du chemin

L'accès OWNER/SERVICE/MCP SHALL vérifier issuer, audience, JWKS et scope même en appel direct depuis le LAN.

#### Scenario: Issuer étranger

- **WHEN** un jeton valide pour une autre audience tente une ressource OWNER
- **THEN** la ressource refuse sans contournement.

### Requirement: Identité OWNER réellement configurée

La gate SHALL recetter device grant RFC 8628, PKCE et KEYCLOAK_OWNER_SUBJECTS sur les deux environnements.

#### Scenario: Sujet OWNER absent

- **WHEN** le runtime ne possède pas de sujet autorisé
- **THEN** l'authentification OWNER est refusée et la recette est NOT_RUN.

### Requirement: SecretStore à privilèges minimaux

Compose SHALL prouver une lecture canari, rotation et restauration ESO avec TLS/RBAC vérifiés.

#### Scenario: Accès canari interdit

- **WHEN** une identité non autorisée tente de lire le secret ESO
- **THEN** le refus est explicite et aucun fallback permissif n'est tenté.
