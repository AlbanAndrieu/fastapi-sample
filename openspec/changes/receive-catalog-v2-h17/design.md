# Conception — Réception inter-dépôts Backstage V2 — H17/F11

## Responsabilités et dépendances

Compose déclare, FastAPI vérifie et projette, Site Alban affiche, OWNER réceptionne.

H05 accepté ; images Cloud et TrueNAS, Compose et Site relevés au même déploiement.

## Décisions

1. Lier chaque reçu au catalogRevision, entityRef, image/digest, horodatage UTC, environnement et ressource hôte.
2. Distinguer versions déclarées, images observées, cible LTS et éventuelles PR Renovate ; absence n'implique pas conformité.

## Sécurité et non-objectifs

Pas de retrait V1, d'upgrade automatique ni de succès inventé pour une cible LTS absente.

Le code et une CI verte ne prouvent pas le déploiement. Chaque reçu conserve environnement, SHA/image, heure UTC, point de vue, résultat attendu/réel et rollback ; `NOT_RUN`, `DENIED`, `SKIPPED` ne sont pas `PASS`.

## Retour arrière

Garder les services et contrats existants tant que les reçus sont incomplets. Les changements de configuration et migrations runtime exigent une décision du propriétaire du dépôt concerné ; aucune activation implicite dans cette PR.
