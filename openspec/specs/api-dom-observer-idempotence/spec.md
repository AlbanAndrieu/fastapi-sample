## Purpose
Garantir que les attributs de dataset sur les éléments DOM surveillés ne sont modifiés que lors de réelles transitions d’état, évitant ainsi toute mutation inutile même sous pression ou boucle d’observation.

## Requirements

### Requirement: aucune mutation d’attribut lors d’une valeur identique
#### Scenario:
`tests/js/api-dom-observer-idempotence.test.mjs::identical TrueNAS semantic status never retriggers observed attribute`

### Requirement: transitions d’état déclenchent une mutation unique par changement effectif
#### Scenario:
`tests/js/api-dom-observer-idempotence.test.mjs::actual status transitions trigger exactly one attribute mutation each`

### Requirement: répétitions sans changement d’état/probe/groupe ne génèrent aucune mutation supplémentaire
#### Scenario:
`tests/js/api-dom-observer-idempotence.test.mjs::unchanged probe lists and group metadata cause no attribute churn`
