## Purpose

Assurer l’idempotence des mutations d’attribut DOM lors du rendu de statuts, garantir qu’aucun déclenchement inutile n’ait lieu pour une valeur identique, et que chaque transition de statut soit traitée une seule fois, sans excès de mutation.

## Requirements

### Requirement: Un changement identique de statut TrueNAS ne redéclenche jamais d’attribut observé

#### Scenario: Application répétée d’un même statut et contrôle du déclenchement unique

Test exact : `tests/js/api-dom-observer-idempotence.test.mjs::identical TrueNAS semantic status never retriggers observed attribute`

### Requirement: Une vraie transition de statut provoque une unique mutation d’attribut par changement

#### Scenario: Passage contrôlé entre différents statuts et vérification d’une mutation par transition

Test exact : `tests/js/api-dom-observer-idempotence.test.mjs::actual status transitions trigger exactly one attribute mutation each`

### Requirement: Les listes de probes et métadonnées de groupes inchangées ne génèrent aucune mutation d’attribut

#### Scenario: Churn absent sur cycles répétés avec valeurs identiques, mutation unique par champ

Test exact : `tests/js/api-dom-observer-idempotence.test.mjs::unchanged probe lists and group metadata cause no attribute churn`