## ADDED Requirements

### Requirement: Journal d'échec de stockage

L'observateur SHALL distinguer un relais accepté, appliqué, périmé, non stocké et non reçu sans divulguer le payload.

#### Scenario: HTTP 202 sans stockage

- **WHEN** l'enregistrement échoue après acceptation réseau
- **THEN** un reçu expurgé permet de diagnostiquer public_status_relay_storage_failed, sans statut sain fictif.

### Requirement: Activation inactive opt-in

L'émission des états inactive SHALL rester désactivée par défaut jusqu'à compatibilité Cloud et décision OWNER avec rollback.

#### Scenario: Absence de décision

- **WHEN** le drapeau Compose n'est pas approuvé
- **THEN** aucun service n'est masqué sur une hypothèse non attestée.

### Requirement: Recette de fraîcheur

La fidélité du relais SHALL exiger catalogRevision concordant, lignes relayées et âge observé inférieur à la fenêtre admise.

#### Scenario: Relais absent

- **WHEN** relayRows est nul ou relayAgeSeconds manque malgré boardState fresh
- **THEN** la réception de ce lot résiduel est NOT_RUN.
