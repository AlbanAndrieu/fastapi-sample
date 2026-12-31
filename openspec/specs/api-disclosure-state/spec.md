## Purpose

Valider les états de disclosure (ouverture/fermeture manuelle des groupes), la robustesse face aux filtres, le distinguo des statuts exporter/prometheus/gatus pour Keycloak, et la capacité déclarée du catalogue indépendamment du monitoring.

## Requirements

### Requirement: Prise en compte du close manuel sur evidence/changement de groupe
Un close manuel sur un groupe de révélation MUST prévaloir sur les defaults du système et sur les changements, même en l'absence du groupe.
#### Scenario: Override manuel
- **WHEN** une fermeture est mémorisée manuellement puis le groupe change ou devient absent
- **THEN** l'état fermé est maintenu
- **Scenario test:** `tests/js/api-disclosure-state.test.mjs::a manual close overrides changing evidence defaults, including absent groups`

### Requirement: Résilience aux filtres ; groupe fermé reste fermé
Les groupes fermés manuellement SHALL rester fermés après application de filtres successifs, même si le filtre réouvre d'autres groupes.
#### Scenario: Groupe fermé conservé malgré filtre
- **WHEN** un filtre modifie l'ouverture des groupes
- **THEN** les groupes manuellement fermés restent clos
- **Scenario test:** `tests/js/api-disclosure-state.test.mjs::reapplying filters leaves manually closed matching groups closed`

### Requirement: Statuts Keycloak : exporter, prometheus, gatus distingués
Les statuts exporter, prometheus et gatus MUST être distingués, et le scrape natif Keycloak identifie les états "missing", "UP", "DOWN".
#### Scenario: Statut scrape Keycloak
- **WHEN** le monitoring donne différentes réponses pour l'exporter, prometheus ou gatus
- **THEN** ils sont tous distingués correctement selon leur source
- **Scenario test:** `tests/js/api-disclosure-state.test.mjs::Keycloak native scrape distinguishes missing, UP and DOWN from Prometheus itself`

### Requirement: Capacité catalogue séparée du status observé
La déclaration de capacité du catalogue MUST être distincte de l'état observé du scrape, et le monitoring peut ne rien observer.
#### Scenario: Capacité et monitoring dissociés
- **WHEN** le catalogue service affiche ou non des jobs/monitors
- **THEN** la capacité du catalogue est distincte de l'état d'observation
- **Scenario test:** `tests/js/api-disclosure-state.test.mjs::catalogue declares capability separately from observed scrape status`
