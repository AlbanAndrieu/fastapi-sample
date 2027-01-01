## Purpose

Ce document spécifie la gestion des états de disclosure des groupes de services, ainsi que l’observation et la distinction des états scrape via Prometheus, telle que vérifiée par les tests JS.

## Requirements

### Requirement: Prise en compte de la fermeture manuelle
- L’état MUST permettre qu’une fermeture manuelle d’un groupe l’emporte sur tout changement par défaut ou absence de groupe.
#### Scenario: a_manual_close_overrides_changing_evidence_defaults_including_absent_groups
- **WHEN** un groupe est fermé manuellement puis divers états sont mémorisés ou absents
- **THEN** la fermeture manuelle prévaut ; la réouverture ou fermeture est répercutée selon l’historique.
- Test exact : `tests/js/api-disclosure-state.test.mjs::a manual close overrides changing evidence defaults, including absent groups`

### Requirement: Conservation de la fermeture lors des filtres
- Les filtres réappliqués MUST conserver la fermeture manuelle des groupes concernés.
#### Scenario: reapplying_filters_leaves_manually_closed_matching_groups_closed
- **WHEN** un filtre est appliqué, retiré ou modifié
- **THEN** les groupes fermés manuellement restent fermés malgré mise à jour des filtres.
- Test exact : `tests/js/api-disclosure-state.test.mjs::reapplying filters leaves manually closed matching groups closed`

### Requirement: Scrape Prometheus natif Keycloak distinction
- La scrape native de Keycloak via Prometheus DOIT distinguer les états manquants, UP et DOWN du service lui-même.
#### Scenario: Keycloak_native_scrape_distinguishes_missing_UP_and_DOWN_from_Prometheus_itself
- **WHEN** les états scrape sont simulés pour Keycloak
- **THEN** l’état exporteur, prometheus et gatus sont distingués : unknown, up, down, unavailable.
- Test exact : `tests/js/api-disclosure-state.test.mjs::Keycloak native scrape distinguishes missing, UP and DOWN from Prometheus itself`

### Requirement: Capacité catalogue séparée du statut scrape observé
- Le catalogue DOIT déclarer la capacité indépendamment du statut scrape observé.
#### Scenario: catalogue_declares_capability_separately_from_observed_scrape_status
- **WHEN** un catalogue annonce des capacités de monitoring et des jobs Prometheus
- **THEN** l’état exporteur et gatus sont rapportés séparément ; l’absence d’observabilité donne null.
- Test exact : `tests/js/api-disclosure-state.test.mjs::catalogue declares capability separately from observed scrape status`