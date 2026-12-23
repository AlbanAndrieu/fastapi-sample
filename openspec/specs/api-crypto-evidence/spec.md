## Purpose
Documenter les exigences de sécurité cryptographique du panneau H13, ses sources d'évidence et les garanties de conformité.

## Requirements

### Requirement: Authentification sécurisée du panneau OWNER
Le panneau H13 crypto ne doit être accessible qu'après authentification d'un OWNER.
#### Scenario:
`tests/js/api-crypto-evidence.test.mjs::H13 crypto panel is installed only with an authenticated OWNER`

### Requirement: Validation explicite de l'évidence crypto
Aucune absence de rapport ou d'évidence non fraîche ne doit être interprétée comme conforme.
#### Scenario:
`tests/js/api-crypto-evidence.test.mjs::no report or stale evidence is not silently mapped to compliant`

### Requirement: Conservation des incertitudes de couverture et politique
L'évidence privée valide doit conserver les incertitudes de couverture et de politique.
#### Scenario:
`tests/js/api-crypto-evidence.test.mjs::valid private evidence preserves coverage and policy uncertainties`

### Requirement: Non-surfacing des champs inconnus et compteurs dangereux
Les champs sources inconnus et compteurs non sûrs ne doivent jamais apparaître dans l'UI.
#### Scenario:
`tests/js/api-crypto-evidence.test.mjs::unknown source fields and unsafe counters cannot surface in the UI`

### Requirement: Liens scans et DefectDojo uniquement publics
Les liens de scans et DefectDojo doivent pointer uniquement vers des dépôts publics validés, jamais vers des adresses LAN ou des hôtes privés.
#### Scenario:
`tests/js/api-crypto-evidence.test.mjs::scan and DefectDojo links point only to reviewed public repositories`