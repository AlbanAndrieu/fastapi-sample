## Purpose
Garantir l'idempotence et la cohérence de la signature de rendu lors de l'observation des filtres dans le DOM.

## Requirements

### Requirement: Pas de reconstruction DOM sur compteurs de filtre inchangés
Lorsque les compteurs de filtre restent inchangés, la structure observée du DOM ne doit pas être reconstruite.
#### Scenario:
`tests/js/api-filter-render-signature.test.mjs::unchanged filter counts never rebuild the observed DOM`

### Requirement: Mutation unique de rendu sur chaque changement d'état du filtre ou d'évidence
Chaque changement d'état du filtre ou d'évidence doit déclencher une unique mutation de rendu.
#### Scenario:
`tests/js/api-filter-render-signature.test.mjs::changes to filter state and evidence each trigger one render`

### Requirement: Liste active de filtres conservée sur cycle observateur identique
La liste active de filtres ne doit pas être vidée lors d'un cycle d'observation identique.
#### Scenario:
`tests/js/api-filter-render-signature.test.mjs::active filter list is not cleared on an identical observer cycle`