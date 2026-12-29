## Purpose
Spécifier le comportement idempotent de l’observateur DOM côté TrueNAS, évitant toute mutation inutile.

## Requirements

### Requirement: Aucun retrigger d’attribut pour un état identique
#### Scenario: `tests/js/api-dom-observer-idempotence.test.mjs::identical TrueNAS semantic status never retriggers observed attribute`
- Si l’état semanticStatus reste identique, aucune mutation d’attribut n’est déclenchée, même sur de nombreux cycles.

### Requirement: Une transition d’état provoque une mutation unique
#### Scenario: `tests/js/api-dom-observer-idempotence.test.mjs::actual status transitions trigger exactly one attribute mutation each`
- Chaque transition réelle d’état génère exactement une mutation d’attribut.
- Aucun changement sur la répétition de la même valeur.

### Requirement: Métadonnées/probes inchangées ne génèrent pas de churn
#### Scenario: `tests/js/api-dom-observer-idempotence.test.mjs::unchanged probe lists and group metadata cause no attribute churn`
- Lorsque les métadonnées ou probes sont stables, aucune mutation supplémentaire n'est comptabilisée.
