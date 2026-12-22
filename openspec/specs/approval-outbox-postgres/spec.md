# approval-outbox-postgres Specification

## Purpose

Spécification de base reconstituée depuis `tests/integration/test_approval_outbox_postgres.py` : contrats PostgreSQL de l'approbation et de son outbox de notification (idempotence, atomicité, `SKIP LOCKED`, expiration). Comportement fusionné et testé (TESTED) quand PostgreSQL est disponible ; un test sauté n'est pas une preuve.

## Requirements

### Requirement: Doublons inertes

L'enregistrement d'une approbation déjà connue MUST être refusé sans créer de seconde approbation ni de second événement outbox.
Preuve : `tests/integration/test_approval_outbox_postgres.py::test_duplicate_approval_and_outbox_event_are_inert`.

#### Scenario: Double enregistrement

- **WHEN** la même approbation est enregistrée deux fois
- **THEN** le premier appel renvoie vrai, le second faux, et chaque table contient une seule ligne

### Requirement: Atomicité approbation et outbox

Une violation de la contrainte `ck_notification_outbox_schedule` MUST annuler toute la transaction, approbation comprise.
Preuve : `tests/integration/test_approval_outbox_postgres.py::test_outbox_check_violation_rolls_back_the_approval`.

#### Scenario: Planification invalide

- **WHEN** l'insertion outbox viole `ck_notification_outbox_schedule`
- **THEN** l'erreur remonte et aucune approbation ni aucun événement ne subsiste

### Requirement: Réclamation exclusive par SKIP LOCKED

Deux workers concurrents MUST NOT réclamer le même événement outbox.
Preuve : `tests/integration/test_approval_outbox_postgres.py::test_two_workers_never_claim_the_same_outbox_row`.

#### Scenario: Deux workers et un observateur

- **WHEN** deux workers réclament chacun un événement pendant qu'un troisième lit sous verrou
- **THEN** les deux événements réclamés sont distincts, l'observateur n'en obtient aucun et les deux restent dus après libération

### Requirement: Approbation expirée jamais listée

La liste des approbations en attente MUST exclure toute approbation dont l'échéance est dépassée à l'heure de référence.
Preuve : `tests/integration/test_approval_outbox_postgres.py::test_expired_pending_approval_is_never_listed`.

#### Scenario: Échéance dépassée

- **WHEN** une approbation créée il y a deux heures expirait après trente minutes
- **THEN** elle est absente de la liste courante mais présente pour une heure de référence antérieure à l'échéance
