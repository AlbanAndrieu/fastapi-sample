## Purpose
Décrire la vérification de la conformité et de la sécurité cryptographique (TLS, SSH) des composants visibles publiquement, basée sur l’agrégation d’évidences et l’exposition contrôlée des résultats dans l’interface web HOMELAB.

## Requirements

### Requirement: installation des panneaux crypto réservée à OWNER authentifié
#### Scenario:
`tests/js/api-crypto-evidence.test.mjs::H13 crypto panel is installed only with an authenticated OWNER`

### Requirement: aucune absence de rapport ou d’évidence périmée n’est masquée comme conforme
#### Scenario:
`tests/js/api-crypto-evidence.test.mjs::no report or stale evidence is not silently mapped to compliant`

### Requirement: conservation de l’incertitude sur la couverture et la politique tant que la vérification n’est pas complète
#### Scenario:
`tests/js/api-crypto-evidence.test.mjs::valid private evidence preserves coverage and policy uncertainties`

### Requirement: filtrage des champs et compteurs non sûrs en entrée, refus des statuts non publics
#### Scenario:
`tests/js/api-crypto-evidence.test.mjs::unknown source fields and unsafe counters cannot surface in the UI`

### Requirement: seuls les dépôts publics et les URLs auditées apparaissent dans les liens des rapports
#### Scenario:
`tests/js/api-crypto-evidence.test.mjs::scan and DefectDojo links point only to reviewed public repositories`
