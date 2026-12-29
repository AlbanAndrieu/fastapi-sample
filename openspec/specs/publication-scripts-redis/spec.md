## Purpose
Vérifier l’exécution réelle des scripts Lua pour le flux RSS et le relai de statut, en intégration avec Redis.

## Requirements

### Requirement: Fusion des producteurs sans doublons et rejoués sans effet
#### Scenario: `tests/integration/test_publication_scripts_redis.py::test_two_producers_merge_without_duplicates_and_replays_change_nothing`

- Les articles publiés par plusieurs producteurs sont fusionnés, sans doublons.
- Les rejoués (même timestamp ou hors ordre) ne modifient pas l’état.
- Les infos d’articles conservées gardent leur ancienneté.

### Requirement: Expiration du flux et des articles
#### Scenario: `tests/integration/test_publication_scripts_redis.py::test_articles_and_the_whole_feed_expire_after_a_day`

- Un article publié avec une ancienne date d’expiration est supprimé du flux après une journée.
- Le flux disparaît sans publication récente.

### Requirement: Invalidation par changement de catalogue ou de modèle de prompt
#### Scenario: `tests/integration/test_publication_scripts_redis.py::test_a_new_catalog_or_prompt_drops_earlier_decisions`

- Une nouvelle révision de catalogue ou un nouveau modèle de prompt élimine les précédentes décisions.

### Requirement: Flux RSS borné, conservation des plus récents
#### Scenario: `tests/integration/test_publication_scripts_redis.py::test_the_feed_is_bounded_and_keeps_the_newest_articles_readable`

- Le flux ne conserve que le nombre maximal d’articles autorisé.
- Les plus anciens sont retirés ; les plus récents restent accessibles.
- Les champs du flux public ne comportent que ceux attendus.

### Requirement: Relai de statut, conservation de la dernière batch et expiration
#### Scenario: `tests/integration/test_publication_scripts_redis.py::test_relay_keeps_only_the_latest_batch_and_expires_it`

- Seule la batch la plus récente est conservée.
- L’expiration est gérée convenablement par Redis.
