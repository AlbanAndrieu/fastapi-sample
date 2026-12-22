# api-cloud-budget Specification

## Purpose

Spécification de base reconstituée depuis `tests/js/api-cloud-budget.test.mjs` : évaluation de la mémoire du process FastAPI Cloud (référence Nano, limite cgroup mesurée) et échantillon déclenché par l'OWNER. Elle décrit un comportement fusionné et testé (TESTED), pas une réception runtime.

## Requirements

### Requirement: Référence Nano distincte du quota d'équipe

L'UI SHALL classer la mémoire du process par rapport à la référence Nano (`unknown` sous 80 %, `warning` à partir de 80 %, `danger` à 100 %) et MUST renvoyer `unknown` sans pourcentage pour une mesure absente ou invalide, sans jamais la présenter comme une consommation du quota d'équipe.
Preuve : `tests/js/api-cloud-budget.test.mjs::Nano reference is never treated as team quota consumption`.

#### Scenario: Mesure absente

- **WHEN** la mesure RSS vaut `null` ou `NaN`
- **THEN** l'évaluation vaut `{ state: "unknown", percentage: null }`

#### Scenario: Seuils de la référence Nano

- **WHEN** la RSS atteint 79 %, 80 % puis 100 % de la référence Nano
- **THEN** l'état vaut successivement `unknown`, `warning` puis `danger`

### Requirement: Échantillon déclenché par l'OWNER, jamais interrogé périodiquement

L'UI SHALL n'interroger `/api/runtime/resources` (`credentials: same-origin`, `cache: no-store`) qu'au clic de l'OWNER et MUST NOT lancer de requête à l'installation ni dupliquer l'écouteur si l'installation est répétée.
Preuve : `tests/js/api-cloud-budget.test.mjs::Cloud process sample is OWNER-initiated and never polled`.

#### Scenario: Installation puis clic

- **WHEN** l'échantillon est installé deux fois puis que l'OWNER clique une fois
- **THEN** une seule requête est émise, la sévérité et le pourcentage de la référence Nano sont affichés et le bouton redevient actif

### Requirement: Échantillon refusé sans usage inventé

L'UI MUST afficher `Restricted`, une sévérité `unknown` et l'exigence d'une session OWNER lorsque l'échantillon est refusé, sans fabriquer de valeur d'usage.
Preuve : `tests/js/api-cloud-budget.test.mjs::Forbidden OWNER sample does not fabricate usage`.

#### Scenario: Réponse 403

- **WHEN** `/api/runtime/resources` répond 403
- **THEN** la mémoire affiche `Restricted`, le statut indique `OWNER session required` et la sévérité vaut `unknown`

### Requirement: Limite cgroup mesurée prioritaire sur la référence Nano

L'évaluation cgroup SHALL calculer le pourcentage depuis `memory_current_bytes` et `memory_limit_bytes` (`warning` à 80 %, `danger` à 100 %) et MUST renvoyer un pourcentage nul (`null`) quand la limite est inconnue.
Preuve : `tests/js/api-cloud-budget.test.mjs::cgroup memory thresholds prioritize actual measured limit over Nano reference`.

#### Scenario: Limite absente

- **WHEN** le cgroup ne déclare pas de limite mémoire
- **THEN** le pourcentage vaut `null` au lieu d'un ratio inventé

#### Scenario: Seuils de la limite mesurée

- **WHEN** l'usage atteint 20 %, 80 % puis 100 % de la limite mesurée
- **THEN** le pourcentage vaut 20 et l'état passe à `warning` puis `danger`

### Requirement: Instantané cgroup OWNER avec RSS séparée

L'instantané OWNER SHALL afficher le pourcentage de la limite cgroup mesurée, la RSS du process séparément et le cumul des OOM kills.
Preuve : `tests/js/api-cloud-budget.test.mjs::owner cgroup snapshot shows real replica percent with RSS separately`.

#### Scenario: Réplique proche de sa limite

- **WHEN** le cgroup utilise 450 MiB sur 500 MiB avec 90 MiB de RSS et 2 OOM kills
- **THEN** la sévérité vaut `warning`, la mémoire affiche 90,0 % de la limite et 90,0 MiB de RSS, et le statut affiche 2 OOM kills cumulés
