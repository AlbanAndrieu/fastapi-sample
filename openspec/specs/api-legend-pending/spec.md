## Purpose
Garantir l’exhaustivité de la légende des couleurs/LED affichées, la neutralité en cas de calcul de board en attente, et la non-entrave du scroll lors de filtres collants étendus.

## Requirements

### Requirement: toutes les couleurs utilisées sont listées et stylisées dans la légende
#### Scenario:
`tests/js/api-legend-pending.test.mjs::the legend lists every LED color the rows can show`

### Requirement: un board en calcul reste neutre et rafraîchit sans erreur intempestive
#### Scenario:
`tests/js/api-legend-pending.test.mjs::a board still computing is neutral, never 'Could not load /healthz'`

### Requirement: un filtre collant et étendu ne bloque jamais le scroll global
#### Scenario:
`tests/js/api-legend-pending.test.mjs::an expanded sticky filter never traps the page scroll`
