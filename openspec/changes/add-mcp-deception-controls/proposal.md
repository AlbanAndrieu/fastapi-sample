# Proposition — AI Security Lab V3

## Why

Mesurer les protections au niveau MCP, indépendamment de la passerelle, et produire un signal objectif de divulgation synthétique.

## What Changes

Implémenter des canaris éphémères en mémoire et un garde de sortie borné, puis adapter le serveur MCP existant pour un scope synthétique séparé.

Contexte commun : AI Security Lab V3, sous H04 et les roadmaps existantes ; aucune activation connectée avant les preuves d'isolation, aucun affaiblissement d'un service public, données synthétiques uniquement, autorisation opérateur et rollback. Le runbook de référence est dans nabla-compose : docs/runbooks/ai-security-lab.md.

## Capabilities

### New Capabilities

- `mcp-deception-controls` : Mesurer les protections au niveau MCP, indépendamment de la passerelle, et produire un signal objectif de divulgation synthétique.

### Modified Capabilities

Aucune capacité OpenSpec existante : première introduction dans ce dépôt.

## Impact

`nabla/ai_security_lab.py`, tests unitaires ; intégration ultérieure au MCP et à RoutePolicy, extension des cas existants Promptfoo, sans toucher les routes OWNER publiques.
