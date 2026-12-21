## Purpose

Valider la chaîne de migration Alembic sur PostgreSQL en assurant que les migrations correspondent au schéma attendu par l’application.

## Requirements

### Requirement: Révision finale cohérente

#### Scenario:
`tests/integration/test_alembic_postgres.py::test_head_is_the_approval_revision`
La révision de tête Alembic (`head`) dans le script de migration doit correspondre à la révision finale attendue (`_OUTBOX_REVISION`).


### Requirement: Migration complète et réversible

#### Scenario:
`tests/integration/test_alembic_postgres.py::test_upgrade_head_on_empty_database_matches_application_metadata`
Une base PostgreSQL vide doit pouvoir être migrée vers la révision de tête sans erreur. La migration doit créer toutes les tables attendues, puis permettre un retour à l’état initial (`downgrade` vers `base`), et remigrer proprement vers la tête, avec un schéma identique à celui déclaré dans `application_metadata`.


### Requirement: Préservation des données et schéma lors des upgrades

#### Scenario:
`tests/integration/test_alembic_postgres.py::test_upgrade_head_keeps_create_all_database_and_rows`
Après peuplement manuel de la base et migration via différentes révisions estampillées, la montée en version (`upgrade head`) doit conserver les données et garantir la conformité du schéma à `application_metadata`.


### Requirement: Tolérance de schéma non estampillé

#### Scenario:
`tests/integration/test_alembic_postgres.py::test_baseline_upgrade_tolerates_unstamped_create_all_schema`
Après création du schéma manuellement (sans estampille/migration), la montée en version (`upgrade head`) via Alembic doit aboutir à un schéma conforme, sans différence avec la déclaration `application_metadata`.
