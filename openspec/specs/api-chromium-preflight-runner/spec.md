## Purpose

Valider le runner de pré-vérification offline pour API UI Chromium : opérations natives sans dépendances réseau, modes mutualisés exclusifs, et sécurité côté opérateur.

## Requirements

### Requirement: Lancement offline natif sans réseau ni dépendances

#### Scenario:
`tests/js/api-chromium-preflight-runner.test.mjs::offline preflight launches native Python without mise, uv or network`
La pré-vérification doit se lancer hors ligne, avec Python natif, sans requête réseau ni dépendance externe, et générer un état JSON complet (aucune fuite de secrets).

### Requirement: Absence de Python native reconnue comme indisponibilité locale

#### Scenario:
`tests/js/api-chromium-preflight-runner.test.mjs::missing native Python is not mislabeled as a remote API outage`
Si le Python local n’est pas disponible, l’état retourné doit indiquer explicitement une indisponibilité locale (`local_runner_unavailable`), sans confusion avec une panne API distante.

### Requirement: Modes safe et full mutuellement exclusifs

#### Scenario:
`tests/js/api-chromium-preflight-runner.test.mjs::safe and full modes cannot run simultaneously`
Le runner doit refuser le lancement simultané en modes `--safe` et `--full`, signalant un état d’erreur spécifique (`invalid_browser_mode`).

### Requirement: safe et operator exclusifs

#### Scenario:
`tests/js/api-chromium-preflight-runner.test.mjs::safe mode and operator mode cannot run simultaneously`
Les modes `--safe` et `--operator` sont également exclusifs ; toute tentative combinée doit provoquer le même état d’erreur.

### Requirement: Sécurité de l’opérateur et absence d’en-têtes secrets

#### Scenario:
`tests/js/api-chromium-preflight-runner.test.mjs::operator mode is forwarded to native preflight runner without credential headers`
Le runner en mode opérateur doit transmettre le paramètre au runner natif sans inclure d’en-têtes sensibles (`X-Diagnostics-Key`), ni fuite de secrets.
