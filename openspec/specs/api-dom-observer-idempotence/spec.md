## Purpose

Ce document spécifie l’idempotence des mutations DOM côté attributs de dataset lors de rendu d’état, selon tests JS.

## Requirements

### Requirement: Mutation idempotente pour statut sémantique identique
- Le changement d’attribut de statut sémantique MUST être idempotent et ne déclenche aucune mutation lorsque la valeur est inchangée.
#### Scenario: identical_TrueNAS_semantic_status_never_retriggers_observed_attribute
- **WHEN** le statut semanticStatus est fixé plusieurs fois à une même valeur
- **THEN** une seule mutation est comptabilisée, les suivantes ne modifient rien.
- Test exact : `tests/js/api-dom-observer-idempotence.test.mjs::identical TrueNAS semantic status never retriggers observed attribute`

### Requirement: Transition effective du statut sémantique
- Toute transition effective du statut sémantique DOIT provoquer une mutation unique.
#### Scenario: actual_status_transitions_trigger_exactly_one_attribute_mutation_each
- **WHEN** le statut évolue (unknown → operational → degraded)
- **THEN** chaque transition produit une seule mutation, les répétitions ne modifient rien.
- Test exact : `tests/js/api-dom-observer-idempotence.test.mjs::actual status transitions trigger exactly one attribute mutation each`

### Requirement: Les listes de probes et métadonnées inchangées NE DOIVENT PAS générer de mutation
- Les listes de probes et métadonnées de groupe MUST rester idempotentes : pas de mutation si valeurs identiques.
#### Scenario: unchanged_probe_lists_and_group_metadata_cause_no_attribute_churn
- **WHEN** une série de valeurs d’attributs (probeKinds, environment...) sont appliquées plusieurs fois sans changement
- **THEN** une seule mutation par attribut, aucune mutation superflue.
- Test exact : `tests/js/api-dom-observer-idempotence.test.mjs::unchanged probe lists and group metadata cause no attribute churn`