## Purpose

Valider l'idempotence et la robustesse des mutations DOM via l'attribut dataset ; garantir que seules les transitions de valeur effectuent une mutation, et que la répétition de valeurs identiques ou les cycles de métadonnées n'induisent aucune mutation supplémentaire.

## Requirements

### Requirement: Valeurs identiques ne déclenchent aucune nouvelle mutation
L'attribut semanticStatus dans le dataset SHALL ne redéclencher aucune mutation si sa valeur ne change pas, même après de multiples cycles.
#### Scenario: Idempotence sur valeurs identiques
- **WHEN** la même valeur semanticStatus est appliquée plusieurs fois de suite
- **THEN** une seule mutation est effectuée
- **Scenario test:** `tests/js/api-dom-observer-idempotence.test.mjs::identical TrueNAS semantic status never retriggers observed attribute`

### Requirement: Une mutation par transition effective de valeur
Une transition effective de valeur MUST déclencher exactement une mutation d'attribut, puis aucune tant que la valeur reste stable.
#### Scenario: Mutation unique par transition de status
- **WHEN** la valeur semanticStatus passe d'un état à un autre
- **THEN** chaque changement effectue une mutation unique, aucune en répétant la même valeur
- **Scenario test:** `tests/js/api-dom-observer-idempotence.test.mjs::actual status transitions trigger exactly one attribute mutation each`

### Requirement: Probe et métadonnées inchangées ne génèrent aucune mutation
Les listes de probe et les métadonnées de groupe dans le dataset MUST ne provoquer aucune mutation tant qu'elles restent inchangées, même après de nombreux cycles.
#### Scenario: Aucun churn sur données inchangées
- **WHEN** les probes ou métadonnées sont appliquées inchangées sur plusieurs cycles
- **THEN** aucune mutation supplémentaire après la première
- **Scenario test:** `tests/js/api-dom-observer-idempotence.test.mjs::unchanged probe lists and group metadata cause no attribute churn`
