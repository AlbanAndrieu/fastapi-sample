## Purpose

Garantir que le DOM observé ne soit reconstruit que lors d’un changement de signature de filtrage, éviter les rendus intempestifs, assurer un déclenchement unique par modification, et préserver la liste active des filtres lors des cycles d’observation identiques.

## Requirements

### Requirement: Un filtre inchangé ne déclenche jamais de reconstruction du DOM observé

#### Scenario: Application répétée du même filtre sur widget, contrôle du déclenchement unique

Test exact : `tests/js/api-filter-render-signature.test.mjs::unchanged filter counts never rebuild the observed DOM`

### Requirement: Toute modification de l’état des filtres ou de l’évidence provoque exactement un rendu

#### Scenario: Passage entre différents états de filtre et evidence et vérification des rendus

Test exact : `tests/js/api-filter-render-signature.test.mjs::changes to filter state and evidence each trigger one render`

### Requirement: La liste active des filtres ne doit jamais être effacée lors d’un cycle d’observation identique

#### Scenario: Préservation des filtres actifs sur cycles identiques, déclenchement uniquement sur changement réel

Test exact : `tests/js/api-filter-render-signature.test.mjs::active filter list is not cleared on an identical observer cycle`