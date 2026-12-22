# alembic-postgres Specification

## Purpose

Spécification de base reconstituée depuis `tests/integration/test_alembic_postgres.py` : chaîne de migrations Alembic sur PostgreSQL alignée sur les métadonnées de l'application. Comportement fusionné et testé (TESTED) quand PostgreSQL est disponible ; un test d'intégration sauté n'est pas une preuve.

## Requirements

### Requirement: Révision de tête attendue

La chaîne Alembic SHALL avoir pour unique tête la révision de l'outbox d'approbation.
Preuve : `tests/integration/test_alembic_postgres.py::test_head_is_the_approval_revision`.

#### Scenario: Lecture de la tête

- **WHEN** le script de migration est chargé
- **THEN** sa tête est `_OUTBOX_REVISION`

### Requirement: Migration complète et réversible

Une base vide SHALL monter à la tête avec le schéma des métadonnées de l'application, redescendre à `base` sans table résiduelle et remonter sans écart de schéma.
Preuve : `tests/integration/test_alembic_postgres.py::test_upgrade_head_on_empty_database_matches_application_metadata`.

#### Scenario: Aller-retour sur base vide

- **WHEN** une base PostgreSQL vide subit `upgrade head`, `downgrade base` puis `upgrade head`
- **THEN** les tables attendues existent à la tête, aucune ne subsiste à `base` et le diff de schéma final est vide

### Requirement: Données conservées lors de la montée de version

La montée à la tête depuis une révision estampillée MUST conserver les lignes existantes et aboutir au schéma des métadonnées.
Preuve : `tests/integration/test_alembic_postgres.py::test_upgrade_head_keeps_create_all_database_and_rows`.

#### Scenario: Base peuplée puis estampillée

- **WHEN** une base créée par `create_all` contenant une ligne est estampillée à une révision antérieure puis montée à la tête
- **THEN** la ligne est conservée et le diff de schéma est vide

### Requirement: Schéma non estampillé toléré

La montée de base SHALL accepter un schéma créé par `create_all` sans estampille Alembic.
Preuve : `tests/integration/test_alembic_postgres.py::test_baseline_upgrade_tolerates_unstamped_create_all_schema`.

#### Scenario: Schéma créé hors Alembic

- **WHEN** `upgrade head` s'exécute sur un schéma créé par `create_all` sans estampille
- **THEN** la révision courante est la tête et le diff de schéma est vide
