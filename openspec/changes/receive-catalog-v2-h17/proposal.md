# Proposition — Réception inter-dépôts Backstage V2 — H17/F11

## Why

La révision V2 concorde déjà mais les digests d'images, la recette OWNER et le rollback du même déploiement restent incomplets. Le rapport versions/LTS/Renovate existe ; la carte de service doit aussi indiquer le risque de mise à niveau et la santé de cette chaîne de surveillance, y compris les alertes OpenCVE.

## What Changes

Recevoir le catalogue et ses versions observées sans recréer les DTO fusionnés ni retirer un lecteur V1 prématurément.

- Étendre la capacité H17 existante avec le slot **Release**, dans la phase Service
  d'Observed protocol path, sur chaque carte diagnostique.
- Rapprocher version exécutée, version déclarée, branche LTS, releases GitHub
  officielles, flux FreshRSS Releases, notifications de vulnérabilités OpenCVE
  et preuves de bon fonctionnement Renovate/Dependabot.
- Présenter les écarts et les sources manquantes, sans assimiler absence de PR,
  absence d'article ou absence d'erreur à une preuve de conformité.

## Capabilities

### New Capabilities

- `catalog-v2-handoff-evidence` : Contrat testable de Réception inter-dépôts Backstage V2 — H17/F11.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; les changements de code déjà fusionnés restent intacts.

## Impact

Propriétaires : Compose déclare les sources et gère FreshRSS/OpenCVE et les bots de ses dépôts ; FastAPI vérifie, corrèle et projette ; Site Alban affiche les vues existantes ; OWNER réceptionne. H21 conserve la recette de publication RSS/LLM ; H13 celle des scanners CTEM. Le suivi Release est indépendant de la classification LLM.

Dépendances : H05 accepté ; images Cloud et TrueNAS, Compose et Site relevés au même déploiement.

Références : `docs/site-architecture-catalog-handoff.md`, `docs/runbooks/h05-service-version-drift.md` et [H21](../verify-freshrss-publishing-h21/tasks.md).
