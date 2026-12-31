## Purpose

Vérifier l'exécution réelle des scripts Lua derrière le flux RSS public et la transmission de statut via Redis.

## Requirements

### Requirement: Publication d'articles sans duplicata ni rajeunissement
Les scripts SHALL publier chaque article avec son identifiant unique sans dupliquer ni rajeunir un article déjà vu.
#### Scenario: Fusion de producteurs et gestion des replays
- **WHEN** deux producteurs publient des articles avec un croisement d'identifiants
- **THEN** chaque article est stocké une seule fois, et un ancien article ne devient pas plus récent
- **Scenario test:** `tests/integration/test_publication_scripts_redis.py::test_two_producers_merge_without_duplicates_and_replays_change_nothing`

### Requirement: Expiration des articles du flux
Les articles et le flux MUST expirer après une limite définie (un jour).
#### Scenario: Expiration du flux et des articles
- **WHEN** un article publié dépasse la durée maximale
- **THEN** il est retiré du flux, et la clé Redis disparaît sans publication récente
- **Scenario test:** `tests/integration/test_publication_scripts_redis.py::test_articles_and_the_whole_feed_expire_after_a_day`

### Requirement: Changement de catalogue ou de prompt
Un nouveau catalogue ou prompt MUST annuler les décisions précédentes et ne garder que les nouveaux articles.
#### Scenario: Publication avec changement de catalogue ou prompt
- **WHEN** un article est publié avec un nouveau catalogue ou un nouveau prompt
- **THEN** seuls les nouveaux articles sont conservés dans le flux
- **Scenario test:** `tests/integration/test_publication_scripts_redis.py::test_a_new_catalog_or_prompt_drops_earlier_decisions`

### Requirement: Limitation et fraîcheur du flux
Le flux RSS MUST garder uniquement les plus récents articles, dans une limite configurée.
#### Scenario: Borne et fraîcheur du flux
- **WHEN** de nombreux articles sont publiés en vagues successives
- **THEN** seuls les plus récents restent accessibles dans le flux public
- **Scenario test:** `tests/integration/test_publication_scripts_redis.py::test_the_feed_is_bounded_and_keeps_the_newest_articles_readable`

### Requirement: Transmission et expiration du batch relayé
Le batch de statut relayé via Redis MUST garder seulement le plus récent et expirer selon la configuration.
#### Scenario: Relais et expiration du batch
- **WHEN** plusieurs batchs sont enregistrés
- **THEN** seul le dernier reste en mémoire et expire au bout de la durée prévue
- **Scenario test:** `tests/integration/test_publication_scripts_redis.py::test_relay_keeps_only_the_latest_batch_and_expires_it`
