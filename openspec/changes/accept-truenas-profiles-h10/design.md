# Conception — Profils TrueNAS et états Running — H10/RUN-01

## Responsabilités et dépendances

Compose détient profils et appId, TrueNAS fournit app.query, FastAPI projette en OWNER.

Inventaire Apps/VM/crons/ZFS, images réelles et session OWNER autorisée.

## Décisions

1. Préserver Declared ≠ Observed ≠ Healthy et Running ≠ Reconciled.
2. Séparer tests de lecture et opérations de reprise réservées au propriétaire Compose.

## Sécurité et non-objectifs

Une App volontairement arrêtée ne doit jamais redémarrer par une lecture FastAPI.

Le code et une CI verte ne prouvent pas le déploiement. Chaque reçu conserve environnement, SHA/image, heure UTC, point de vue, résultat attendu/réel et rollback ; `NOT_RUN`, `DENIED`, `SKIPPED` ne sont pas `PASS`.

## Retour arrière

Garder les services et contrats existants tant que les reçus sont incomplets. Les changements de configuration et migrations runtime exigent une décision du propriétaire du dépôt concerné ; aucune activation implicite dans cette PR.
