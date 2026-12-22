# Proposition — Outils WebMCP publics de l'UI FastAPI

## Why

Le Site Alban expose déjà des outils WebMCP publics en lecture seule ([nabla-site-alban#423](https://github.com/AlbanAndrieu/nabla-site-alban/pull/423)). L'UI FastAPI n'offre aux agents du navigateur que le DOM. Exposer les mêmes projections publiques sous forme d'outils typés donne aux agents une lecture fiable du statut homelab, sans scraping ni élévation de privilège.

## What Changes

Ajouter un module JavaScript de l'UI FastAPI qui, seulement si l'API WebMCP du navigateur existe (brouillon W3C Web Machine Learning CG, origin trials Chrome/Edge), enregistre quelques outils en lecture seule sur les routes publiques existantes. Sans cette API, rien n'est chargé ni exécuté. Aucune nouvelle route serveur, aucun accès OWNER/SERVICE, aucune modification du serveur MCP existant.

## Capabilities

### New Capabilities

- `webmcp-public-tools` : outils WebMCP anonymes, en lecture seule, limités aux projections publiques déjà servies par FastAPI.

### Modified Capabilities

Aucune.

## Impact

`nabla/api/assets/` (nouveau module et chargement conditionnel), tests `tests/js/`, éventuellement la CSP de `nabla/routes.py` si le chargement l'exige. Le serveur MCP authentifié et `RoutePolicy` restent inchangés.
