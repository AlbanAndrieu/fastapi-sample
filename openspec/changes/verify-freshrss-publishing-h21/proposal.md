# Proposition — Chaîne FreshRSS → Langfuse → LiteLLM → FastAPI — H21/F16

## Why

Le pipeline existe mais la fraîcheur de publication, le cron unique et les identités ne disposent pas de recette runtime complète.

## What Changes

Recetter la chaîne à visibilité bornée et interdire une publication Site avant acceptation.

## Capabilities

### New Capabilities

- `freshrss-publishing-evidence` : Contrat de Chaîne FreshRSS → Langfuse → LiteLLM → FastAPI — H21/F16.

### Modified Capabilities

Aucune capacité acceptée n'est modifiée ; conserver le code fusionné existant.

## Impact

Propriétaires : Compose détient cron, FreshRSS et secret HMAC ; FastAPI classe et publie ; Site Alban consomme après réception.

Dépendances : Prompt Langfuse production validé ; clés de transport sans exposition ; plage horaire maîtrisée.

Références : `docs/runbooks/freshrss-ai-publication.md`.
