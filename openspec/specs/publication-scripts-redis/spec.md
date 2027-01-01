## Purpose

Ce document spécifie le comportement attendu de la publication RSS via Redis et du relai de statut, tels que vérifiés par les tests d'intégration.

## Requirements

### Requirement: Fusion sans doublons et stabilité contre les replays
- Les scripts de publication doivent fusionner plusieurs producteurs sans créer de doublon ni rendre un article plus récent que sa date réelle.
- Les replays ou publications simultanées n'entraînent aucun changement ni duplication.
#### Scenario: test_two_producers_merge_without_duplicates_and_replays_change_nothing
- **WHEN** deux producteurs publient successivement des articles avec recouvrement
en utilisant Redis
- **THEN** l'ensemble fusionné contient chaque article unique, leur date n'est jamais rajeunie, et toute tentative de publication simultanée ou hors ordre est ignorée.
- Test exact : `tests/integration/test_publication_scripts_redis.py::test_two_producers_merge_without_duplicates_and_replays_change_nothing`

### Requirement: Expiration des articles et du flux
- Les articles expirent après une journée sans nouvelle publication.
- Le flux RSS disparaît si aucun nouvel article n'est publié.
#### Scenario: test_articles_and_the_whole_feed_expire_after_a_day
- **WHEN** un article est publié après expiration maximale et un autre à l'instant
- **THEN** seul l'article récent reste accessible, et le flux a une durée de vie ajustée.
- Test exact : `tests/integration/test_publication_scripts_redis.py::test_articles_and_the_whole_feed_expire_after_a_day`

### Requirement: Changement de catalogue ou prompt
- Un nouveau catalogue ou prompt réinitialise les décisions précédentes.
#### Scenario: test_a_new_catalog_or_prompt_drops_earlier_decisions
- **WHEN** un nouvel article est publié avec un catalogue ou prompt différent
- **THEN** seuls les articles du nouveau contexte restent disponibles.
- Test exact : `tests/integration/test_publication_scripts_redis.py::test_a_new_catalog_or_prompt_drops_earlier_decisions`

### Requirement: Taille du flux RSS
- Le flux conserve uniquement les articles les plus récents, jusqu'à une taille maximale.
#### Scenario: test_the_feed_is_bounded_and_keeps_the_newest_articles_readable
- **WHEN** une série d'articles est publiée en plusieurs vagues
- **THEN** seul le nombre maximal d'articles les plus récents reste dans le flux, chaque article ne contient que les champs publics attendus.
- Test exact : `tests/integration/test_publication_scripts_redis.py::test_the_feed_is_bounded_and_keeps_the_newest_articles_readable`

### Requirement: Relai de statut unique et expiration
- Le relai de statut conserve uniquement le lot le plus récent, ancien ou replay ignoré.
- Ce relai expire après une durée définie si non renouvelé.
#### Scenario: test_relay_keeps_only_the_latest_batch_and_expires_it
- **WHEN** plusieurs lots avec marqueurs et dates sont publiés
- **THEN** seul le plus récent est conservé, l'ancien ou les replays sont ignorés, et le relai expire automatiquement en l'absence de mise à jour.
- Test exact : `tests/integration/test_publication_scripts_redis.py::test_relay_keeps_only_the_latest_batch_and_expires_it`