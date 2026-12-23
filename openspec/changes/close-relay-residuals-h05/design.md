# Conception — Résidus du relais TrueNAS/Cloud — H05/F03/F09

## Responsabilités et dépendances

FastAPI journalise ; Compose contrôle le drapeau ; OWNER décide l'activation.

Preuve 109/109 conservée ; SHA/image Cloud compatibles et catalogRevision identique.

## Décisions

1. Un HTTP 202 n'atteste pas l'application en stockage : isoler émission, réception, cache et projection.
2. Des observations absentes, stale ou DENIED ne doivent jamais être promues à UP/DOWN.

## Sécurité et non-objectifs

Aucun nouveau probe Cloud→LAN ; SEND_INACTIVE est actif côté Compose depuis nabla-compose#627 ; retour arrière `false`.

Le code et une CI verte ne prouvent pas le déploiement. Chaque reçu conserve environnement, SHA/image, heure UTC, point de vue, résultat attendu/réel et rollback ; `NOT_RUN`, `DENIED`, `SKIPPED` ne sont pas `PASS`.

## Retour arrière

Garder les services et contrats existants tant que les reçus sont incomplets. Les changements de configuration et migrations runtime exigent une décision du propriétaire du dépôt concerné ; aucune activation implicite dans cette PR.
