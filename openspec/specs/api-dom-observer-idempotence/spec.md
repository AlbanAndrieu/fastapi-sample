## Purpose
Garantir la stabilité et l'idempotence des changements d'attributs DOM lors de l'observation du statut sémantique TrueNAS.

## Requirements

### Requirement: Idempotence sur statut sémantique identique
Un statut sémantique TrueNAS identique ne doit jamais déclencher de modification répétée de l'attribut observé.
#### Scenario:
`tests/js/api-dom-observer-idempotence.test.mjs::identical TrueNAS semantic status never retriggers observed attribute`

### Requirement: Unicité de mutation sur chaque transition effective du statut
Chaque transition effective de statut doit déclencher une unique mutation d'attribut.
#### Scenario:
`tests/js/api-dom-observer-idempotence.test.mjs::actual status transitions trigger exactly one attribute mutation each`

### Requirement: Stabilité sans modification sur listes/probes/groupes inchangés
Aucune modification d'attribut ne doit survenir lorsque les listes de probes ou métadonnées de groupe restent inchangées.
#### Scenario:
`tests/js/api-dom-observer-idempotence.test.mjs::unchanged probe lists and group metadata cause no attribute churn`