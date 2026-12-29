## Purpose
Spécifier la stabilité du catalogue d’inventaire des services, la réconciliation des états et la gestion des observations dans le homelab.

## Requirements

### Requirement: Stabilité des identités de carte et verdicts lors de rotations ou échecs
#### Scenario: `tests/js/api-catalog-inventory-stability.test.mjs::rotating and failed observations keep card identities and last verdict; new failures win`
- Les observations qui tournent ou échouent conservent l’identité et le verdict de la carte ; une nouvelle défaillance est prioritaire.

### Requirement: Présence d’hébergement externe explicite sans obligation Cloudflare
#### Scenario: `tests/js/api-catalog-inventory-stability.test.mjs::explicit external hosting does not require Cloudflare but observed drift still warns`
- Un site explicitement hébergé en externe ne requiert pas Cloudflare ; cependant, un drift constaté fait remonter un avertissement.
- Un état de sécurité “fail” est signalé.

### Requirement: Conservation de l’échantillon historique et protection contre l’effacement injustifié
#### Scenario: `tests/js/api-catalog-inventory-stability.test.mjs::cached first paint is historical; missing healthz sample cannot erase catalog evidence`
- Le "premier paint" mis en cache est historique et ne doit pas être effacé par absence d’échantillon healthz.
- La preuve du catalogue reste même sans nouvelle observation.
