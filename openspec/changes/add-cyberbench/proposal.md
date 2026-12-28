# Proposition — Nabla CyberBench et assistance cyber (CB-01/05/07)

## Why

Comparer les modèles spécialisés sur les usages DevSecOps du homelab avant d'adopter un SOC, SOAR ou XDR. Le benchmark AISEC existant de six cas juridiques et les canaris MCP restent inchangés.

## What Changes

- P0 : corpus de 120 cas synthétiques, runner Promptfoo existant, vérités terrain indépendantes, mesures et critères de qualification par modèle et domaine.
- P1 : enrichissement CTEM en lecture seule et export d'agrégats CyberBench versionnés pour Atlas.
- P2 : assistant d'investigation SOC en lecture seule ; P3 : étude XDR/Deception à partir des preuves reçues, sans action automatique.

## Capabilities

### New Capabilities

- `cyberbench-evaluation` : comparaison reproductible des modèles cyber et recommandations traçables.

### Modified Capabilities

Aucune. Réutiliser `evaluate-model-security-aisec`, `receive-ctem-crypto-h13`, `receive-catalog-v2-h17` et les canaris MCP sans modifier leur acceptation.

## Impact

FastAPI est propriétaire du corpus, runner, contrat de résultats, recommandation et projection. Compose possède routes/collecte, Workstation capacité GPU, Site Alban présentation, OpenClaw revue des propositions. H17/H05/H13 et H04/H16 restent les gates de réception applicables ; les fixtures hors ligne ne les rouvrent pas. Aucun modèle, scan, accès cloud ou service activé par ce changement.
