## ADDED Requirements

### Requirement: Reprise sans état fictif

La vue SHALL préserver les états pending/stale/scheduled/unknown pendant le réveil, et ne jamais créer de OK ou DOWN à partir d'une absence de preuve.

#### Scenario: Retour après veille

- **WHEN** une visite mobile reprend après plusieurs heures d'inactivité ou perte réseau
- **THEN** le cache historique est présenté comme stale, puis revalidé avant toute promotion.

### Requirement: Frontière public/OWNER

La page publique SHALL rester assainie et n'initier aucun appel OWNER anonyme, y compris pendant une reprise.

#### Scenario: Utilisateur anonyme

- **WHEN** le navigateur recharge la vue après coupure
- **THEN** aucun endpoint privé n'est invoqué ni exposé.

### Requirement: Métriques et provenance

L'instrumentation SHALL rapporter les latences cold/warm/revisit et les métriques hôte par source, en distinguant absentes et zéro.

#### Scenario: Prometheus indisponible

- **WHEN** une source CPU, RAM, ZFS ou Redis ne répond pas
- **THEN** la métrique est UNVERIFIED/NOT_RUN et non mise artificiellement à 0.
