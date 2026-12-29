## Purpose
Spécifier la preuve de politique crypto, sa conformité, son exposition et la conservation en UI, selon les tests JS.

## Requirements

### Requirement: Installation du panneau crypto uniquement pour OWNER authentifié
#### Scenario: `tests/js/api-crypto-evidence.test.mjs::H13 crypto panel is installed only with an authenticated OWNER`
- Le panneau de preuve crypto s’installe exclusivement pour un OWNER authentifié ; les assets incluent et déclenchent ce comportement.
- Les réglages « credentials » et « cache » sont stricts ; pas de fonctions sensibles ou persistances non voulues.

### Requirement: Non mapping silencieux d’un rapport absent ou des preuves obsolètes à « compliant »
#### Scenario: `tests/js/api-crypto-evidence.test.mjs::no report or stale evidence is not silently mapped to compliant`
- L’absence de rapport ou de preuve obsolète ne donne jamais l’état « compliant ».

### Requirement: Conservation de la couverture et des incertitudes sur les politiques
#### Scenario: `tests/js/api-crypto-evidence.test.mjs::valid private evidence preserves coverage and policy uncertainties`
- Les rapports privés valides gardent la couverture, les incertitudes sur la politique et n’étendent pas la conformité ou enforcement.

### Requirement: Rejet des champs inconnus ou des compteurs non sûrs dans l’UI
#### Scenario: `tests/js/api-crypto-evidence.test.mjs::unknown source fields and unsafe counters cannot surface in the UI`
- Aucun champ inconnu, secret ou compteur non sûr n’est affiché en UI ; toute anomalie mène à « UNVERIFIED ».

### Requirement: Liens scan/review uniquement vers des dépôts publics audités
#### Scenario: `tests/js/api-crypto-evidence.test.mjs::scan and DefectDojo links point only to reviewed public repositories`
- Les liens scan et DefectDojo ne pointent que vers des dépôts publics vérifiés, sans adresses ou hôtes privés.
