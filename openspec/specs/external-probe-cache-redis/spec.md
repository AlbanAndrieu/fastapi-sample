## Purpose

Valider l’intégration Redis pour la gestion du cache des sondes externes : expiration, schéma, verrouillage, cohérence inter-réplicas et quotas de providers.

## Requirements

### Requirement: Expiration correcte des enveloppes de cache

#### Scenario:
`tests/integration/test_external_probe_cache_redis.py::test_real_redis_envelope_expires`
Une enveloppe de cache sauvegardée dans Redis doit expirer après le TTL prévu et ne plus être lisible.

### Requirement: Rejet des schémas inconnus

#### Scenario:
`tests/integration/test_external_probe_cache_redis.py::test_real_redis_rejects_unknown_cache_schema`
Si une enveloppe de cache possède un numéro de schéma inconnu, elle doit être rejetée à la lecture (aucune donnée retournée).

### Requirement: Verrou Redis contrôlé par token

#### Scenario:
`tests/integration/test_external_probe_cache_redis.py::test_real_redis_lock_release_requires_owner_token`
Acquisition d’un verrou Redis doit être exclusive (un token seulement). Seul le token ayant acquis le verrou peut le relâcher, sinon le verrou reste inchangé.

### Requirement: Réutilisation du cache après reset local

#### Scenario:
`tests/integration/test_external_probe_cache_redis.py::test_real_redis_reuses_cached_result_after_local_replica_reset`
Après un reset du cache local, la valeur sauvegardée dans Redis doit être réutilisée sans rechargement, garantissant la cohérence inter-réplicas.

### Requirement: Quotas de provider partagés en multi-réplica

#### Scenario:
`tests/integration/test_external_probe_cache_redis.py::test_real_redis_shares_provider_rate_budget_across_replicas`
Les quotas de requêtes pour un provider doivent être partagés entre toutes les réplicas applicatives ; l’admission d’une requête doit respecter la limite Redis sur l’ensemble.
