## Purpose

Garantir l'intégrité, le vieillissement, la gestion de concurrence et la projection publique du flux d'articles RSS, ainsi que le relais de statut, via Redis et scripts Lua.

## Requirements

### Requirement: La fusion de producteurs ne génère ni doublons ni vieillissement inapproprié

#### Scenario: Fusion de deux lots d'articles et relecture sans duplication

Test exact : `tests/integration/test_publication_scripts_redis.py::test_two_producers_merge_without_duplicates_and_replays_change_nothing`

### Requirement: Les articles et le flux expirent après une journée sans publication

#### Scenario: Expiration automatique des articles les plus anciens et du flux lors de l'absence de nouvelles publications

Test exact : `tests/integration/test_publication_scripts_redis.py::test_articles_and_the_whole_feed_expire_after_a_day`

### Requirement: Les modifications de catalogue ou de version de prompt provoquent la purge des décisions antérieures

#### Scenario: Ajout d'un nouvel article avec modification de catalogue ou de prompt

Test exact : `tests/integration/test_publication_scripts_redis.py::test_a_new_catalog_or_prompt_drops_earlier_decisions`

### Requirement: Le flux est borné et ne conserve que les articles les plus récents, lisibles par projection publique

#### Scenario: Publication massive et vérification du bornage et de la projection publique

Test exact : `tests/integration/test_publication_scripts_redis.py::test_the_feed_is_bounded_and_keeps_the_newest_articles_readable`

### Requirement: Le relais ne conserve que le dernier lot et expire correctement

#### Scenario: Écriture et replay de lots de relais, puis vérification d’expiration

Test exact : `tests/integration/test_publication_scripts_redis.py::test_relay_keeps_only_the_latest_batch_and_expires_it`