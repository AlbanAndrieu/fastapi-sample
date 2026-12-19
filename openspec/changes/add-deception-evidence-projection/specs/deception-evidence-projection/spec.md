## ADDED Requirements

### Requirement: Projection autorisée

FastAPI SHALL ne projeter que des preuves validées et expurgées sous une autorisation OWNER.

#### Scenario: Appel non autorisé
- **WHEN** un client sans scope OWNER requiert les preuves
- **THEN** l'accès est refusé sans divulgation de contenu.

### Requirement: État fidèle

FastAPI SHALL conserver provenance, révision, fraîcheur et différence entre non exécuté, refusé et réceptionné.

#### Scenario: Preuve manquante
- **WHEN** le reçu est absent, périmé, invalide ou d'une autre révision
- **THEN** la projection indique NOT_RUN, STALE ou refus et jamais OK/ACCEPTED.

### Requirement: Contrat de profil

Le système SHALL afficher le plan de profil, raisons d'arrêt et indicateurs agrégés sans déclencher de transition.

#### Scenario: Consultation de DECEPTION
- **WHEN** l'opérateur consulte un profil bloqué
- **THEN** l'UI indique BLOCKED et les prérequis, sans proposer d'activation implicite.
