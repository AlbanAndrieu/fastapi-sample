## Purpose

Valider les contrats PostgreSQL de l’outbox d’approbation, en couvrant : les inserts dupliqués, la gestion transactionnelle des violations CHECK, la concurrence sur SKIP LOCKED, et l’expiration des demandes.

## Requirements

### Requirement: Inserts dupliqués et outbox inerte

#### Scenario:
`tests/integration/test_approval_outbox_postgres.py::test_duplicate_approval_and_outbox_event_are_inert`
Enregistrement d’une demande d’approbation déjà existante ou d’un événement outbox dupliqué doit ne rien ajouter ou affecter.

### Requirement: Rollback sur violation CHECK outbox

#### Scenario:
`tests/integration/test_approval_outbox_postgres.py::test_outbox_check_violation_rolls_back_the_approval`
Si une violation CHECK (contrainte ck_notification_outbox_schedule) survient lors de l’insertion dans l’outbox, la transaction doit être annulée, et aucun enregistrement ne doit subsister.

### Requirement: Isolation via SKIP LOCKED entre deux workers

#### Scenario:
`tests/integration/test_approval_outbox_postgres.py::test_two_workers_never_claim_the_same_outbox_row`
Deux workers concurrentiels utilisant FOR UPDATE SKIP LOCKED ne doivent jamais réclamer le même événement outbox. Les rows claims simultanés sont toujours distincts ; la lecture par un troisième observer donne zéro pendant le verrouillage.

### Requirement: Expiration correcte des approvals pending

#### Scenario:
`tests/integration/test_approval_outbox_postgres.py::test_expired_pending_approval_is_never_listed`
Une demande d’approbation expirée ne doit jamais être listée comme pending ; seules les entrées actives ou fraîchement expirées sont listées selon l’heure de référence.
