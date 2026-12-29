## Purpose
Spécifier gestion d’état de disclosure, du masquage des groupes, et distinction des états d’exporters (Keycloak, Prometheus).

## Requirements

### Requirement: Fermeture manuelle prioritaire sur changements ou absents
#### Scenario: `tests/js/api-disclosure-state.test.mjs::a manual close overrides changing evidence defaults, including absent groups`
- Une fermeture manuelle d’un groupe prime sur les changements de valeurs ou les groupes absents et reste mémorisée.

### Requirement: Filtres réappliqués n’effacent pas une fermeture manuelle
#### Scenario: `tests/js/api-disclosure-state.test.mjs::reapplying filters leaves manually closed matching groups closed`
- Même si un filtre est réappliqué, les groupes fermés manuellement restent fermés, sauf si le filtre les inclus.

### Requirement: Scrape Keycloak distingue « missing », « UP », « DOWN » et Prometheus
#### Scenario: `tests/js/api-disclosure-state.test.mjs::Keycloak native scrape distinguishes missing, UP and DOWN from Prometheus itself`
- L’état Keycloak distingue entre manquant, UP, DOWN et la disponibilité Prometheus.

### Requirement: La capacité du catalogue séparée de l’état du scrape
#### Scenario: `tests/js/api-disclosure-state.test.mjs::catalogue declares capability separately from observed scrape status`
- Le catalogue annonce la capacité indépendamment de l’état observé ; « exporter » et « gatus » sont distingués.
- Les services sans télémétrie sont explicitement notés.
