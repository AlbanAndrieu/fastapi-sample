## Purpose

Ce document spécifie la gestion idempotente du rendu des filtres et signatures DOM lors du filtrage, selon les tests JS.

## Requirements

### Requirement: Comptage identique de filtres ne doit jamais reconstruire le DOM observé
- Le DOM MUST être stable quand le comptage des filtres reste inchangé.
#### Scenario: unchanged_filter_counts_never_rebuild_the_observed_DOM
- **WHEN** un widget reçoit des mises à jour répétées avec le même comptage de filtres
- **THEN** une seule opération de rendu se produit, les suivantes ne changent rien.
- Test exact : `tests/js/api-filter-render-signature.test.mjs::unchanged filter counts never rebuild the observed DOM`

### Requirement: Changement du filtre d’état/evidence déclenche un rendu
- Chaque modification de filtre ou d’état DOIT déclencher un unique rendu.
#### Scenario: changes_to_filter_state_and_evidence_each_trigger_one_render
- **WHEN** le widget voit une succession de valeurs de signature modifiées
- **THEN** chaque changement de valeur produit un seul rendu, la répétition ne modifie rien.
- Test exact : `tests/js/api-filter-render-signature.test.mjs::changes to filter state and evidence each trigger one render`

### Requirement: Les listes de filtres actives NE DOIVENT PAS être effacées sur cycle identique
- Lors d’une observation identique, la liste active de filtres MUST rester intacte.
#### Scenario: active_filter_list_is_not_cleared_on_an_identical_observer_cycle
- **WHEN** un widget réapplique un cycle identique sur les filtres actifs
- **THEN** les filtres restent appliqués, il n’y a pas de perte ou de suppression.
- Test exact : `tests/js/api-filter-render-signature.test.mjs::active filter list is not cleared on an identical observer cycle`