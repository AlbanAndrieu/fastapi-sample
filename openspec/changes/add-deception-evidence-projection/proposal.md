# Proposition — Restitution des preuves privées du Deception Lab

## Why

Restitution des preuves privées du Deception Lab. Ce changement migre uniquement les résidus nécessaires à H04 et à la démonstration IA, sans modifier l'ordre du portefeuille.

## What Changes

Migrer la partie HP-07/TP-08 appartenant à FastAPI : compléter le DTO/preview existant avec les reçus privés et agrégats autorisés.

## Capabilities

### New Capabilities

- `deception-evidence-projection` : Restitution des preuves privées du Deception Lab.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée dans cette migration documentaire.

## Impact

Consommer un contrat versionné expurgé de Compose ; réutiliser Catalogue V2, RoutePolicy OWNER, projection CTEM et UI existante. Pas de nouveau collecteur guest, pas d'API publique de données brutes ni de détails OWNER sur site public.
