## Purpose
Garantir que la reconstruction du DOM observé par les widgets de filtrage n’est déclenchée que par un changement réel d’état ou de sélection, et jamais par répétition sans modification.

## Requirements

### Requirement: aucune reconstruction du DOM sans modification effective des filtres
#### Scenario:
`tests/js/api-filter-render-signature.test.mjs::unchanged filter counts never rebuild the observed DOM`

### Requirement: chaque changement de filtre ou d’évidence déclenche un rendu unique
#### Scenario:
`tests/js/api-filter-render-signature.test.mjs::changes to filter state and evidence each trigger one render`

### Requirement: la liste des filtres actifs reste stable en l’absence de cycle modificateur
#### Scenario:
`tests/js/api-filter-render-signature.test.mjs::active filter list is not cleared on an identical observer cycle`
