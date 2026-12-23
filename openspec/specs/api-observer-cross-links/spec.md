## Purpose
Garantir la cohérence et la sécurité des liens entre sections inaccessibles de différents observateurs, et l'intégrité du DOM.

## Requirements

### Requirement: Section indisponible liée à la même section sur autre observateur
Une section indisponible sur un observateur doit fournir un lien vers la même section sur l'autre observateur.
#### Scenario:
`tests/js/api-observer-cross-links.test.mjs::a section unavailable on one observer links to the same section on the other`