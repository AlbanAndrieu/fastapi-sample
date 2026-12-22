# api-chromium-preflight-runner Specification

## Purpose

Spécification de base reconstituée depuis `tests/js/api-chromium-preflight-runner.test.mjs` : préflight hors ligne du diagnostic UI/API Chromium (`scripts/diagnose-production-api-ui-freeze.mjs`), exclusivité des modes et absence d'en-tête d'accréditation. Comportement fusionné et testé (TESTED), sans réception runtime.

## Requirements

### Requirement: Préflight hors ligne avec Python natif

Le préflight SHALL s'exécuter avec le Python natif, sans mise, uv ni réseau, et MUST émettre un état JSON reconnu (sortie 0 si `browser_binary_ready`, 2 sinon) sans divulguer de secret.
Preuve : `tests/js/api-chromium-preflight-runner.test.mjs::offline preflight launches native Python without mise, uv or network`.

#### Scenario: Préflight TrueNAS hors ligne

- **WHEN** `diagnose-production-api-ui-freeze.mjs truenas --preflight` s'exécute avec un Python natif disponible
- **THEN** l'état JSON est reconnu, aucune requête réseau n'est envoyée et la sortie d'erreur ne contient aucun secret

### Requirement: Python absent signalé comme indisponibilité locale

Le runner MUST signaler l'absence du Python natif par l'état `local_runner_unavailable` et MUST NOT la présenter comme une panne de l'API distante.
Preuve : `tests/js/api-chromium-preflight-runner.test.mjs::missing native Python is not mislabeled as a remote API outage`.

#### Scenario: Interpréteur introuvable

- **WHEN** l'interpréteur Python configuré est introuvable
- **THEN** le runner sort en 2 avec l'état `local_runner_unavailable` et jamais `main_thread_unresponsive`

### Requirement: Modes de navigation exclusifs

Le runner MUST refuser toute combinaison de `--safe` avec `--full` ou `--operator` par l'état `invalid_browser_mode`.
Preuves : `tests/js/api-chromium-preflight-runner.test.mjs::safe and full modes cannot run simultaneously` et `tests/js/api-chromium-preflight-runner.test.mjs::safe mode and operator mode cannot run simultaneously`.

#### Scenario: Modes safe et full combinés

- **WHEN** `--safe` et `--full` sont passés ensemble
- **THEN** le runner sort en 2 avec l'état `invalid_browser_mode`

#### Scenario: Modes safe et operator combinés

- **WHEN** `--safe` et `--operator` sont passés ensemble
- **THEN** le runner sort en 2 avec l'état `invalid_browser_mode`

### Requirement: Mode opérateur transmis sans en-tête d'accréditation

Le runner SHALL transmettre le mode opérateur au préflight natif par `API_UI_OPERATOR` et MUST NOT contenir d'en-tête `X-Diagnostics-Key`.
Preuve : `tests/js/api-chromium-preflight-runner.test.mjs::operator mode is forwarded to native preflight runner without credential headers`.

#### Scenario: Option operator

- **WHEN** `--operator` est présent
- **THEN** `API_UI_OPERATOR` vaut `1` et aucun en-tête d'accréditation n'est construit par le runner
