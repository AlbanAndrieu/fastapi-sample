# Conception — Identité Keycloak et secrets ESO/Talos — H16

## Responsabilités et dépendances

Compose configure Keycloak/ESO/RBAC/TLS ; FastAPI valide issuer/JWKS/audience/scopes.

H10 reçue pour la couche de déploiement ; contrôles Cloudflare Access maintenus.

## Décisions

1. Chaque chemin de l'API et du MCP doit conserver une autorisation scoped indépendante du passage par LiteLLM.
2. ESO ne publie que des statuts assainis, sans valeurs secrètes ou rôle administrateur.

## Sécurité et non-objectifs

Pas de jeton ou secret dans Git, pas de nouveau Vault/OpenBao, ni retrait ROPC non reçu.

Le code et une CI verte ne prouvent pas le déploiement. Chaque reçu conserve environnement, SHA/image, heure UTC, point de vue, résultat attendu/réel et rollback ; `NOT_RUN`, `DENIED`, `SKIPPED` ne sont pas `PASS`.

## Retour arrière

Garder les services et contrats existants tant que les reçus sont incomplets. Les changements de configuration et migrations runtime exigent une décision du propriétaire du dépôt concerné ; aucune activation implicite dans cette PR.
