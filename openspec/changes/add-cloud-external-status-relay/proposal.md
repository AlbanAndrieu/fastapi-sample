# Proposition — Relay inverse Cloud → TrueNAS (H05/H17)

## Why

Le Relay existant transmet les observations internes de TrueNAS à FastAPI Cloud. L'opérateur TrueNAS doit également disposer de preuves réellement observées depuis Internet, indépendantes du DNS split-horizon, des routes LAN et des déclarations Terraform.

## What Changes

- Publier un lot borné et authentifié des observations externes existantes de FastAPI Cloud (DNS, TCP, TLS/HTTPS, HTTP, Tunnel, Access, jeton et politique lorsque effectivement observés).
- Consommer ce lot par lecture sortante depuis TrueNAS, sans ouvrir de port entrant ni lancer de nouvelles sondes Cloud→LAN.
- Présenter les deux points de vue séparément, leur fraîcheur, leur couverture et les divergences.

## Capabilities

### New Capabilities

- `cloud-external-status-relay` : preuves externes signées, vérifiables et séparées des verdicts internes.

### Modified Capabilities

Aucune : le Relay TrueNAS→Cloud et ses réceptions H05 restent intacts.

## Impact

FastAPI possède producteur, schéma, consommateur et UI ; Compose possède la configuration opt-in, les secrets scellés et la recette H05/H17. Pas de déploiement, nouvelle exposition ou scan actif dans cette spécification.
