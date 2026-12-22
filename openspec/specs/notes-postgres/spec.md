# notes-postgres Specification

## Purpose

Spécification de base reconstituée depuis `tests/integration/test_notes_postgres.py` : migration de la table `note` héritée vers des types PostgreSQL stricts et CRUD après migration. Comportement fusionné et testé (TESTED) quand PostgreSQL est disponible ; un test sauté n'est pas une preuve.

## Requirements

### Requirement: Migration réversible de la table note

La migration SHALL convertir `completed` en `boolean` et `created_date` en `timestamp with time zone` en conservant les lignes, et son retour arrière MUST restaurer les types hérités et les données.
Preuve : `tests/integration/test_notes_postgres.py::test_migration_upgrade_and_downgrade_roundtrip`.

#### Scenario: Aller-retour sur la table héritée

- **WHEN** la table `note` héritée subit la montée puis le retour arrière
- **THEN** les types stricts puis hérités sont observés et les lignes sont conservées à chaque étape

### Requirement: Valeur completed inconnue refusée

La migration MUST échouer sur une valeur `completed` non reconnue et laisser le schéma hérité intact.
Preuve : `tests/integration/test_notes_postgres.py::test_migration_refuses_unknown_completed_values`.

#### Scenario: Valeur « maybe »

- **WHEN** une ligne héritée contient `completed = 'maybe'`
- **THEN** la montée lève une `IntegrityError` et `completed` reste `character varying`

### Requirement: CRUD après migration

Après migration, la création, la lecture, la mise à jour, la liste et la suppression de notes SHALL fonctionner avec des dates UTC conservées.
Preuve : `tests/integration/test_notes_postgres.py::test_crud_roundtrip_after_migration`.

#### Scenario: Cycle CRUD complet

- **WHEN** une note est créée, relue, modifiée, listée avec les notes héritées puis supprimée
- **THEN** la date reste en UTC et inchangée, la liste contient les notes héritées et modifiées, et la note supprimée n'est plus lisible
