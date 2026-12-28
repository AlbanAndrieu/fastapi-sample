## Purpose

Garantir la stabilité et la cohérence de l’inventaire des services du catalogue, la persistance du verdict lors de rotations ou d’échecs, et la gestion correcte des politiques d’exposition, y compris les situations d’hébergement externe.

## Requirements

### Requirement: Les observations successives conservent les identités des cartes et le dernier verdict ; les nouveaux échecs prennent le pas

#### Scenario: Rotations et échecs successifs sur plusieurs services

Test exact : `tests/js/api-catalog-inventory-stability.test.mjs::rotating and failed observations keep card identities and last verdict; new failures win`

### Requirement: L’hébergement externe explicite ne requiert pas Cloudflare, mais une dérive observée déclenche un avertissement ou un échec de politique

#### Scenario: Statut attendu, warning en cas de dérive, et fail si politique de sécurité échoue

Test exact : `tests/js/api-catalog-inventory-stability.test.mjs::explicit external hosting does not require Cloudflare but observed drift still warns`

### Requirement: Le "cached first paint" reste historique et la perte de l’échantillon healthz ne peut effacer la preuve de catalogage

#### Scenario: Preuve conservée dans l’inventaire malgré l’absence de nouveaux échantillons

Test exact : `tests/js/api-catalog-inventory-stability.test.mjs::cached first paint is historical; missing healthz sample cannot erase catalog evidence`