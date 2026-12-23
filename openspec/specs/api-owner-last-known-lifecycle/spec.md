## Purpose
Garantir l'effacement du DOM historique OWNER lors de révocation, et empêcher tout retour après réponse tardive, sauf pour une nouvelle session authentifiée.

## Requirements

### Requirement: Effacement du DOM historique OWNER dès révocation
Le DOM historique OWNER doit être effacé dès révocation, et aucune réponse tardive ne doit le restaurer.
#### Scenario:
`tests/js/api-owner-last-known-lifecycle.test.mjs::historical OWNER DOM clears on revocation and late responses cannot restore it`