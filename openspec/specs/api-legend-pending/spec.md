## Purpose
Garantir la complétude, la neutralité en cas de calcul en attente, et la non-blocage des filtres étendus de la légende de statut santé.

## Requirements

### Requirement: La légende liste toutes les couleurs LED affichées
La légende doit énumérer chaque couleur LED que les lignes peuvent afficher.
#### Scenario:
`tests/js/api-legend-pending.test.mjs::the legend lists every LED color the rows can show`

### Requirement: Neutralité de la board en calcul ; échecs restent rouges
Une board encore en calcul est affichée comme neutre et ne doit jamais indiquer 'Could not load /healthz', tandis qu'un vrai échec reste rouge.
#### Scenario:
`tests/js/api-legend-pending.test.mjs::a board still computing is neutral, never 'Could not load /healthz'`

### Requirement: Filtres étendus collants ne doivent pas bloquer le scroll
Un filtre global collant étendu ne doit jamais piéger le scroll de la page.
#### Scenario:
`tests/js/api-legend-pending.test.mjs::an expanded sticky filter never traps the page scroll`