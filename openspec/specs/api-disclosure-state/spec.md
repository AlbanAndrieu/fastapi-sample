## Purpose

Garantir la gestion correcte des états de divulgation manuelle, la préservation des choix explicites de fermeture, le filtrage intelligent des groupes de services, et la distinction de statuts d’exporter et de télémétrie issus de la surveillance Keycloak ou Prometheus.

## Requirements

### Requirement: Une fermeture manuelle prédomine sur les changements implicites, même si des groupes sont absents

#### Scenario: Priorité aux choix de l’utilisateur de fermeture, y compris via `remember`, et résolution robuste

Test exact : `tests/js/api-disclosure-state.test.mjs::a manual close overrides changing evidence defaults, including absent groups`

### Requirement: Le filtrage conserve les états fermés manuellement pour les groupes correspondants

#### Scenario: Application de filtres successifs sans effacer la mémoire des fermetures manuelles

Test exact : `tests/js/api-disclosure-state.test.mjs::reapplying filters leaves manually closed matching groups closed`

### Requirement: Scrape Keycloak distingue les statuts manquants, UP et DOWN, séparément de Prometheus

#### Scenario: Cas d’usage Keycloak avec états exporter et Prometheus indépendants

Test exact : `tests/js/api-disclosure-state.test.mjs::Keycloak native scrape distinguishes missing, UP and DOWN from Prometheus itself`

### Requirement: Le catalogue sépare la déclaration de capacité de scrape du statut observé, y compris les cas sans télémétrie

#### Scenario: Service avec jobs dynamiques, statuts exporter et gatus, et gestion absence de télémétrie

Test exact : `tests/js/api-disclosure-state.test.mjs::catalogue declares capability separately from observed scrape status`