## Purpose

Valider la migration et les opérations CRUD sur la table `note` PostgreSQL, en assurant l’intégrité des types, la gestion d’historique et le respect des valeurs supportées.

## Requirements

### Requirement: Migration upgrade/downgrade roundtrip

#### Scenario:
`tests/integration/test_notes_postgres.py::test_migration_upgrade_and_downgrade_roundtrip`
La migration Alembic doit convertir une table `note` legacy (types, valeurs) vers le nouveau schéma, puis être idempotente et réversible avec conservation des données et types attendus.

### Requirement: Refus des valeurs inconnues pour completed

#### Scenario:
`tests/integration/test_notes_postgres.py::test_migration_refuses_unknown_completed_values`
La migration doit échouer si une valeur inattendue (hors "True", "False", "true") est détectée pour le champ `completed`. L’opération doit être atomique.

### Requirement: Cycle complet CRUD après migration

#### Scenario:
`tests/integration/test_notes_postgres.py::test_crud_roundtrip_after_migration`
Toutes les opérations CRUD (création, lecture, mise à jour, suppression) sur la table `note` doivent fonctionner correctement après la migration : conformité des champs, conversion UTC, cycle complet de l’historique.
