## Purpose
Définir le comportement attendu des scripts Lua exécutés via Redis pour la gestion du fil RSS public et du relais de statut, vérifié par des tests d'intégration réels (sans mock).

## Requirements

### Requirement: fusion de publications concurrentes sans duplication ni rajeunissement d’articles
#### Scenario:
`tests/integration/test_publication_scripts_redis.py::test_two_producers_merge_without_duplicates_and_replays_change_nothing`

### Requirement: expiration automatique des articles et du fil complet au bout d’une journée
#### Scenario:
`tests/integration/test_publication_scripts_redis.py::test_articles_and_the_whole_feed_expire_after_a_day`

### Requirement: remplacement du catalogue ou du prompt efface les décisions antérieures
#### Scenario:
`tests/integration/test_publication_scripts_redis.py::test_a_new_catalog_or_prompt_drops_earlier_decisions`

### Requirement: conservation bornée et ordonnée des articles les plus récents
#### Scenario:
`tests/integration/test_publication_scripts_redis.py::test_the_feed_is_bounded_and_keeps_the_newest_articles_readable`

### Requirement: le relais de statut ne garde que le dernier batch observé et l’expire
#### Scenario:
`tests/integration/test_publication_scripts_redis.py::test_relay_keeps_only_the_latest_batch_and_expires_it`
