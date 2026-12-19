# Conception — Durcissement RoutePolicy et qualité CI — P2/Atlas L3

## Responsabilités et dépendances

FastAPI : RoutePolicy, tests et CI ; Compose : contrat partagé public-topology et images Postgres/Redis temporaires.

Identité H16, règles GitHub CI et aucun bypass d'authentification ou de scanner.

## Décisions

1. Tester les points d'entrée JWT, WebSocket, A2A, ASGI et MCP avec issuer/audience/JWKS indisponible.
2. Pour chaque suite d'intégration CI, enregistrer une exécution réelle sur Postgres/Redis éphémères et vérifier le contrat /api/public-topology avec Compose.

## Sécurité et non-objectifs

Ne pas déclasser les checks, ne pas substituer SKIPPED à PASSED, ne pas refactorer sans défaut mesuré.

Les tâches ne remplacent pas la preuve CODED/TESTED/DEPLOYED/ACCEPTED par SHA, image, environnement, date, refus et rollback.

## Retour arrière

Conserver les anciennes routes et outils jusqu'à réception indépendante, puis désactiver uniquement le nouveau comportement après décision OWNER. Aucun déploiement implicite.
