## Purpose

Garantir que le panneau de preuves cryptographiques (crypto panel) est installé uniquement avec un OWNER authentifié et que le traitement des preuves respecte les politiques de conformité et d’enforcement, en évitant toute fuite de données sensibles ou d'adresses privées.

## Requirements

### Requirement: Installation sécurisée du crypto panel
#### Scenario:
- Le panneau crypto (H13) est installé uniquement si l'utilisateur est authentifié en tant qu'OWNER.
- Test référent : `tests/js/api-crypto-evidence.test.mjs::H13 crypto panel is installed only with an authenticated OWNER`

### Requirement: Gestion correcte de l'absence ou de la fraîcheur des preuves
#### Scenario:
- Aucun rapport ou preuve obsolète n'est interprété à tort comme conforme.
- Test référent : `tests/js/api-crypto-evidence.test.mjs::no report or stale evidence is not silently mapped to compliant`

### Requirement: Conservation des incertitudes de couverture et de politique
#### Scenario:
- Les preuves privées valides conservent les incertitudes de couverture ou de politiques.
- Test référent : `tests/js/api-crypto-evidence.test.mjs::valid private evidence preserves coverage and policy uncertainties`

### Requirement: Absence de fuite de champs inconnus ou de compteurs non sûrs
#### Scenario:
- Aucune donnée sensible ou inconnue ne doit apparaître dans l'UI ou les résultats.
- Test référent : `tests/js/api-crypto-evidence.test.mjs::unknown source fields and unsafe counters cannot surface in the UI`

### Requirement: Liens de rapport vers des dépôts publics uniquement
#### Scenario:
- Les liens de scan et DefectDojo renvoient uniquement vers les dépôts publics validés et jamais vers des adresses LAN ou hôtes privés.
- Test référent : `tests/js/api-crypto-evidence.test.mjs::scan and DefectDojo links point only to reviewed public repositories`
