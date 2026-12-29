## Purpose
Spécifier la logique de signature de rendu du DOM selon filtre, pour éviter tout rebuild ou effacement injustifié.

## Requirements

### Requirement: Les compteurs de filtres inchangés n’entraînent aucun rebuild du DOM
#### Scenario: `tests/js/api-filter-render-signature.test.mjs::unchanged filter counts never rebuild the observed DOM`
- Si les filtres restent inchangés, aucune reconstruction du DOM observé n’est déclenchée.

### Requirement: Tout changement de filtre ou d’évidence provoque un render unique
#### Scenario: `tests/js/api-filter-render-signature.test.mjs::changes to filter state and evidence each trigger one render`
- Chaque modification d’état de filtre ou de preuve génère un rendu unique.

### Requirement: Liste active de filtre non effacée sur cycle observer identique
#### Scenario: `tests/js/api-filter-render-signature.test.mjs::active filter list is not cleared on an identical observer cycle`
- La liste active des filtres reste intacte, aucun cycle observer identique ne l’efface.
