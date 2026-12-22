# external-probe-cache-redis Specification

## Purpose

Spécification de base reconstituée depuis `tests/integration/test_external_probe_cache_redis.py` : cache Redis des sondes externes (expiration, schéma, verrou, partage entre réplicas et budget des fournisseurs). Comportement fusionné et testé (TESTED) quand Redis est disponible ; un test sauté n'est pas une preuve.

## Requirements

### Requirement: Expiration des enveloppes

Une enveloppe de cache SHALL être lisible jusqu'à son TTL puis MUST disparaître.
Preuve : `tests/integration/test_external_probe_cache_redis.py::test_real_redis_envelope_expires`.

#### Scenario: TTL écoulé

- **WHEN** une enveloppe est écrite avec un TTL d'une seconde puis relue après expiration
- **THEN** elle est d'abord relue à l'identique puis n'est plus renvoyée

### Requirement: Schéma inconnu rejeté

La lecture MUST ignorer une enveloppe dont la version de schéma est inconnue.
Preuve : `tests/integration/test_external_probe_cache_redis.py::test_real_redis_rejects_unknown_cache_schema`.

#### Scenario: Version de schéma étrangère

- **WHEN** Redis contient une enveloppe d'un schéma inconnu
- **THEN** la lecture ne renvoie aucune donnée

### Requirement: Verrou libéré par son seul détenteur

Le verrou SHALL être exclusif et MUST NOT être libéré par un jeton différent de celui qui l'a acquis.
Preuve : `tests/integration/test_external_probe_cache_redis.py::test_real_redis_lock_release_requires_owner_token`.

#### Scenario: Libération par un tiers

- **WHEN** un second jeton tente d'acquérir puis de libérer un verrou détenu
- **THEN** l'acquisition échoue, le verrou garde le jeton initial et seul ce jeton le libère

### Requirement: Cache partagé entre réplicas

Après la perte du cache local d'une réplica, le résultat SHALL être servi depuis Redis sans nouvel appel à l'origine.
Preuve : `tests/integration/test_external_probe_cache_redis.py::test_real_redis_reuses_cached_result_after_local_replica_reset`.

#### Scenario: Réinitialisation du cache local

- **WHEN** le cache local est vidé après un premier appel à l'origine
- **THEN** le second appel provient de la couche `redis`, marqué `cached`, avec la même valeur et un seul appel à l'origine

### Requirement: Budget de fournisseur partagé

Le budget de requêtes d'un fournisseur SHALL être compté dans Redis pour toutes les réplicas et MUST refuser l'admission au-delà de la limite.
Preuve : `tests/integration/test_external_probe_cache_redis.py::test_real_redis_shares_provider_rate_budget_across_replicas`.

#### Scenario: Troisième requête au-delà d'un budget de deux

- **WHEN** trois admissions sont demandées depuis des réplicas distinctes pour un budget de deux
- **THEN** les deux premières sont admises, la troisième refusée avec un compte partagé de 3
