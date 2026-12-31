## Purpose

Valider la gestion de l'évidence cryptographique dans l'API, la conformité, la sécurité des données, l'origine des liens de rapport, et la fiabilité de la couverture.

## Requirements

### Requirement: Installation du panneau crypto uniquement pour OWNER authentifié
Le panneau crypto H13 SHALL être installé seulement si le propriétaire est authentifié, et ses composants doivent exiger `same-origin`, aucun cache persistant, et éviter les éléments dangereux côté client.
#### Scenario: Installation conditionnelle du panneau crypto
- **WHEN** le propriétaire est authentifié sur l'UI
- **THEN** le panneau crypto et ses assets sont chargés selon la politique stricte
- **Scenario test:** `tests/js/api-crypto-evidence.test.mjs::H13 crypto panel is installed only with an authenticated OWNER`

### Requirement: Absence de rapport ou d'évidence obsolète
L'absence de rapport ou d'évidence obsolète MUST être signalée comme "NOT_RUN", jamais comme "compliant".
#### Scenario: Aucune évidence ou rapport obsolète
- **WHEN** il n'y a pas de rapport ou l'évidence est périmée
- **THEN** le statut renvoyé est "NOT_RUN", la couverture reste nulle
- **Scenario test:** `tests/js/api-crypto-evidence.test.mjs::no report or stale evidence is not silently mapped to compliant`

### Requirement: Couverture et incertitudes conservées pour évidence privée valide
Une évidence privée valide MUST préserver sa couverture, ses incertitudes de politique et sa compliance, sans fausse certification.
#### Scenario: Évidence privée valide
- **WHEN** une évidence privée est reçue, avec observations partielles ou incertaines
- **THEN** toutes les incertitudes sont conservées et le résumé le mentionne
- **Scenario test:** `tests/js/api-crypto-evidence.test.mjs::valid private evidence preserves coverage and policy uncertainties`

### Requirement: Source inconnue ou compteurs non sûrs exclus du UI
Les champs inconnus, secrets ou compteurs non sûrs MUST être exclus de l'UI, tout statut falsifiable reste "UNVERIFIED".
#### Scenario: Sources inconnues et données non sûres
- **WHEN** un champ secret ou un compteur anormal est présent
- **THEN** il n'est pas visible côté UI et le statut est "UNVERIFIED"
- **Scenario test:** `tests/js/api-crypto-evidence.test.mjs::unknown source fields and unsafe counters cannot surface in the UI`

### Requirement: Liens scans et DefectDojo publics uniquement
Les liens vers les scans ou la DefectDojo UI MUST pointer vers les dépôts publics validés sans adresse privée ou synthétique.
#### Scenario: Liens de rapport publics
- **WHEN** les liens sont générés par REPORT_LINKS
- **THEN** ils pointent uniquement vers des dépôts GitHub ou DefectDojo publics, jamais en LAN
- **Scenario test:** `tests/js/api-crypto-evidence.test.mjs::scan and DefectDojo links point only to reviewed public repositories`
