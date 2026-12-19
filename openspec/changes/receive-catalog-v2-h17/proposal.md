# Proposition — Réception inter-dépôts Backstage V2 — H17/F11

## Why

La révision V2 concorde déjà mais les digests d'images, la recette OWNER et le rollback du même déploiement restent incomplets.

## What Changes

Recevoir le catalogue et ses versions observées sans recréer les DTO fusionnés ni retirer un lecteur V1 prématurément.

## Capabilities

### New Capabilities

- `catalog-v2-handoff-evidence` : Contrat testable de Réception inter-dépôts Backstage V2 — H17/F11.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; les changements de code déjà fusionnés restent intacts.

## Impact

Propriétaires : Compose déclare, FastAPI vérifie et projette, Site Alban affiche, OWNER réceptionne.

Dépendances : H05 accepté ; images Cloud et TrueNAS, Compose et Site relevés au même déploiement.

Références : `docs/site-architecture-catalog-handoff.md`.
