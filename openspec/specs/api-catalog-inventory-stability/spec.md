## Purpose

Valider la stabilité du catalogue de services, la conservation des verdicts et des identités de cartes lors des états rotatifs ou des échecs, ainsi que la gestion de l'hébergement externe.

## Requirements

### Requirement: Conservation des identités et verdicts lors de rotations ou d'échecs
Le service inventory MUST conserver les identités des cartes et le dernier verdict lors de rotations de services ou d'échecs, en priorisant les nouveaux échecs.
#### Scenario: Gestion de rotations, échecs, et conservation
- **WHEN** plusieurs observations successives modifient l'état des services (rotations, échecs nouveaux, inconnus)
- **THEN** les identités de cartes sont conservées et le verdict le plus récent est prioritaire
- **Scenario test:** `tests/js/api-catalog-inventory-stability.test.mjs::rotating and failed observations keep card identities and last verdict; new failures win`

### Requirement: Hébergement externe sans obligation Cloudflare ; drift signalé
La présentation de la politique d'exposition de service SHALL afficher "expected" pour un service explicitement externe hébergé sans tunnel Cloudflare. Un drift observé ou un échec de politique de sécurité MUST être signalé par un statut "warn" ou "fail".
#### Scenario: Hébergement externe et drift de sécurité
- **WHEN** un service est défini comme externe et hébergé
- **THEN** pas d'obligation Cloudflare ; drift ou échec de politique de sécurité affiche "warn" ou "fail"
- **Scenario test:** `tests/js/api-catalog-inventory-stability.test.mjs::explicit external hosting does not require Cloudflare but observed drift still warns`

### Requirement: Conservation du verdict historique et résistance à l'absence de preuve de santé
La première observation en cache MUST garder la carte comme historique, et l'absence de preuve de santé ne doit pas effacer l'évidence du catalogue.
#### Scenario: Conservation historique et preuve de santé
- **WHEN** une première observation est "stale" ou qu'un échantillon healthz manque
- **THEN** la carte est conservée comme historique et l'état du catalogue est maintenu
- **Scenario test:** `tests/js/api-catalog-inventory-stability.test.mjs::cached first paint is historical; missing healthz sample cannot erase catalog evidence`
