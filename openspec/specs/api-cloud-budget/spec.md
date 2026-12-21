## Purpose

Spécifier les comportements liés à l’évaluation du budget de process cloud, usage mémoire, quotas réels, et feedback utilisateur selon tests JS.

## Requirements

### Requirement: Référence Nano ignorée hors seuils de quota

#### Scenario:
`tests/js/api-cloud-budget.test.mjs::Nano reference is never treated as team quota consumption`
L’évaluation mémoire considérant la référence Nano ne doit signaler un état "unknown" sous 80%, "warning" à 80%, "danger" à 100%, mais jamais comme consommation de quota de l’équipe.

### Requirement: Sample cloud OWNER uniquement, jamais en polling

#### Scenario:
`tests/js/api-cloud-budget.test.mjs::Cloud process sample is OWNER-initiated and never polled`
Le sample de process cloud doit être déclenché par l’OWNER (jamais par polling automatique), afficher le pourcentage, le statut, et la sévérité selon le seuil mesuré.

### Requirement: Sample interdit ne fabrique pas usage

#### Scenario:
`tests/js/api-cloud-budget.test.mjs::Forbidden OWNER sample does not fabricate usage`
Si un sample est interdit (statut 403), il doit afficher "Restricted", état "unknown" et mentionner que la session OWNER est requise.

### Requirement: Limite cgroup prioritaire sur Nano

#### Scenario:
`tests/js/api-cloud-budget.test.mjs::cgroup memory thresholds prioritize actual measured limit over Nano reference`
L’évaluation mémoire par cgroup doit prendre en compte la limite mesurée, donner la sévérité et le pourcentage réel d’usage, et faire primer cette valeur sur la référence Nano.

### Requirement: Snapshot cgroup OWNER affiche RSS séparé

#### Scenario:
`tests/js/api-cloud-budget.test.mjs::owner cgroup snapshot shows real replica percent with RSS separately`
Le snapshot OWNER doit afficher le pourcentage mesuré/déclaré, l’utilisation RSS séparée, et le nombre d’OOM kills cumulés, dans l’état et la sévérité attendue.
