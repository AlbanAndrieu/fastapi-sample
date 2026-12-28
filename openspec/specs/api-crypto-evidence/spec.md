## Purpose

Garantir la conformité, la sécurité et l’auditabilité de la preuve cryptographique et TLS, y compris la gestion des politiques d’exposition, la préservation des incertitudes, et la publication de rapports sur des référentiels publics uniquement.

## Requirements

### Requirement: Le panneau crypto H13 n’est installé que pour un OWNER authentifié

#### Scenario: Vérification des imports, de l'installation conditionnelle et de l’absence de contournement de l’authentification

Test exact : `tests/js/api-crypto-evidence.test.mjs::H13 crypto panel is installed only with an authenticated OWNER`

### Requirement: L’absence de rapport ou de preuve obsolète n’entraîne pas de conformité

#### Scenario: Absence de rapport et statut NOT_RUN, aucun mapping silencieux à compliant

Test exact : `tests/js/api-crypto-evidence.test.mjs::no report or stale evidence is not silently mapped to compliant`

### Requirement: La preuve privée valide conserve la couverture et les incertitudes de politique

#### Scenario: Rapport avec segments incomplètement couverts, politique non vérifiée, résumé correct

Test exact : `tests/js/api-crypto-evidence.test.mjs::valid private evidence preserves coverage and policy uncertainties`

### Requirement: Les champs sources inconnus ou dangereux ne sont jamais exposés dans l’UI, ni validés

#### Scenario: Exclusion de champs non sûrs et contournement des statuts invalides en UI

Test exact : `tests/js/api-crypto-evidence.test.mjs::unknown source fields and unsafe counters cannot surface in the UI`

### Requirement: Les liens de scan et DefectDojo pointent uniquement vers des référentiels publics contrôlés

#### Scenario: Vérification des liens publics, sans fuite LAN ni hôte privé dans les assets publiés

Test exact : `tests/js/api-crypto-evidence.test.mjs::scan and DefectDojo links point only to reviewed public repositories`