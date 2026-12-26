## ADDED Requirements

### Requirement: Quatre reçus cohérents

La réception H17 SHALL comparer Compose, Cloud/TrueNAS, Site Alban et OWNER sur une révision et un déploiement identiques.

#### Scenario: Divergence entre sources

- **WHEN** une source publie un autre catalogRevision ou une autre image
- **THEN** le statut de réception demeure NOT_RUN ou UNVERIFIED et V1 reste disponible.

### Requirement: Versions probantes

La comparaison SHALL distinguer version déclarée, version effectivement servie, politique LTS et preuve Renovate.

#### Scenario: Politique LTS non renseignée

- **WHEN** un service manque de releasePolicy.ltsProduct vérifiable
- **THEN** l'information est not_applicable et non « à jour ».

### Requirement: Frontières OWNER

Le contrat SHALL conserver les refus anonymes et de mauvaise portée et une procédure de retour arrière.

#### Scenario: Requête non autorisée

- **WHEN** une session anonyme ou SERVICE non admise lit une preuve OWNER
- **THEN** la route répond 401/403 sans exposer de détails internes.

### Requirement: Capacité de télémétrie canonique

Le consommateur SHALL utiliser les capacités Gatus/Prometheus de la révision V2
vérifiée, sans inventaire parallèle de jobs ou appels par service.

#### Scenario: Métrique manquante
- **WHEN** la déclaration existe mais les échantillons sont absents ou périmés
- **THEN** l'UI indique une observation inconnue, distincte d'une sonde non configurée et d'un échec réel ; le scrape ne constitue pas une preuve de disponibilité applicative.
