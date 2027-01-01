## Purpose

Ce document spécifie la stabilité et la gestion des observations dans l’inventaire de services API, telles que vérifiées par les tests JavaScript.

## Requirements

### Requirement: Conservation des identités et verdicts lors de rotations et échecs
- L’inventaire MUST garder l’identité des cartes et le dernier verdict lors des rotations ou des échecs, la nouvelle défaillance l’emportant.
#### Scenario: rotating_and_failed_observations_keep_card_identities_and_last_verdict_new_failures_win
- **WHEN** plusieurs observations de l’état des services sont réalisées avec changements et échecs
- **THEN** chaque service conserve son identité, le dernier verdict est retenu, et une nouvelle défaillance prévaut.
- Test exact : `tests/js/api-catalog-inventory-stability.test.mjs::rotating and failed observations keep card identities and last verdict; new failures win`

### Requirement: Hébergement externe explicite
- Le statut d’hébergement externe MUST ne pas requérir Cloudflare, mais toute dérive observée doit remonter un avertissement.
#### Scenario: explicit_external_hosting_does_not_require_cloudflare_but_observed_drift_still_warns
- **WHEN** un site externe est signalé avec diverses observations de tunnel ou de politique de sécurité
- **THEN** le statut attendu est maintenu, mais une dérive (Cloudflare tunnel observé, politique de sécurité défaillante) déclenche un avertissement ou un échec.
- Test exact : `tests/js/api-catalog-inventory-stability.test.mjs::explicit external hosting does not require Cloudflare but observed drift still warns`

### Requirement: Conservation des preuves historiques et des verdicts
- L’inventaire MUST conserver la première preuve peinte même en l’absence d’échantillon santé.
- Tout échantillon absent NE PEUT PAS effacer la preuve du catalogue.
#### Scenario: cached_first_paint_is_historical_missing_healthz_sample_cannot_erase_catalog_evidence
- **WHEN** une observation historique existe et la santé observée n’est pas disponible
- **THEN** l’identité et le verdict précédents sont conservés, et la preuve catalogue persiste.
- Test exact : `tests/js/api-catalog-inventory-stability.test.mjs::cached first paint is historical; missing healthz sample cannot erase catalog evidence`