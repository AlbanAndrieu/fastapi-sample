## ADDED Requirements

### Requirement: Reprise sans état fictif

La vue SHALL préserver les états pending/stale/scheduled/unknown pendant le réveil, et ne jamais créer de OK ou DOWN à partir d'une absence de preuve.

#### Scenario: Retour après veille

- **WHEN** une visite mobile reprend après plusieurs heures d'inactivité ou perte réseau
- **THEN** le cache historique est présenté comme stale, puis revalidé avant toute promotion.

### Requirement: Frontière public/OWNER

La page publique SHALL rester assainie et n'initier aucun appel OWNER anonyme, y compris pendant une reprise.

#### Scenario: Utilisateur anonyme

- **WHEN** le navigateur recharge la vue après coupure
- **THEN** aucun endpoint privé n'est invoqué ni exposé.

### Requirement: Métriques et provenance

L'instrumentation SHALL rapporter les latences cold/warm/revisit et les métriques hôte par source, en distinguant absentes et zéro.

#### Scenario: Prometheus indisponible

- **WHEN** une source CPU, RAM, ZFS ou Redis ne répond pas
- **THEN** la métrique est UNVERIFIED/NOT_RUN et non mise artificiellement à 0.

### Requirement: Préservation des drill-downs

La vue opérateur SHALL conserver le choix explicite ouvert ou fermé par identité stable pendant les rafraîchissements automatiques et appliquer les valeurs par défaut uniquement à la première apparition.

#### Scenario: Groupe critique fermé manuellement

- **WHEN** la personne ferme le groupe Critical core platform puis plusieurs rafraîchissements se succèdent
- **THEN** le groupe reste fermé tout en mettant à jour ses données ; les autres groupes et sous-sections conservent leurs propres états.

#### Scenario: Résultat d'un nouveau filtre

- **WHEN** un nouveau filtre est explicitement sélectionné
- **THEN** ses résultats peuvent être révélés une fois, mais une fermeture ultérieure n'est pas annulée par le polling.

### Requirement: Preuves Keycloak indépendantes

La vue SHALL distinguer la disponibilité réseau, la readiness et le scrape Prometheus du service Keycloak ; une observation sur une cible interne remplacée SHALL NOT être attribuée à la nouvelle cible.

#### Scenario: Scrape natif absent ou en échec

- **WHEN** la série native `up{job="keycloak"}` est absente ou vaut zéro
- **THEN** l'absence de série est inconnue et zéro indique un échec du scrape, sans inventer ni masquer une panne TCP ou applicative.
