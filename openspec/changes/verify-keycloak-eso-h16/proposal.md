# Proposition — Identité Keycloak et secrets ESO/Talos — H16

## Why

Les flux OIDC existent mais la réception OWNER, ESO, scopes MCP et rotations de secrets est incomplète.

## What Changes

Vérifier les refus et parcours RFC 8628/PKCE, ainsi que l'observation ESO sans coffre supplémentaire.

## Capabilities

### New Capabilities

- `keycloak-eso-identity-acceptance` : Contrat testable de Identité Keycloak et secrets ESO/Talos — H16.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; les changements de code déjà fusionnés restent intacts.

## Impact

Propriétaires : Compose configure Keycloak/ESO/RBAC/TLS ; FastAPI valide issuer/JWKS/audience/scopes.

Dépendances : H10 reçue pour la couche de déploiement ; contrôles Cloudflare Access maintenus.

Références : `docs/adr-0001-workstation-identity-broker.md`.
