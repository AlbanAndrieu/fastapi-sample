## ADDED Requirements

### Requirement: Non-réactivation

La réception H10 SHALL prouver qu'une App désactivée reste arrêtée après reboot, upgrade et retour arrière.

#### Scenario: App volontairement STOPPED

- **WHEN** un redémarrage TrueNAS se produit
- **THEN** l'App ne se réactive pas automatiquement et n'est pas qualifiée de panne.

### Requirement: Running fidèle

La projection OWNER SHALL distinguer Running=True, False et Unknown selon l'observation courante, même si le binding est en_sync.

#### Scenario: Conteneur manquant

- **WHEN** un containerService déclaré n'est pas observé
- **THEN** Running reste Unknown, sans succès supposé.

### Requirement: Identité Gatus exacte

Le rapprochement SHALL utiliser l'appId ou containerService déclaré par Compose et jamais un titre de présentation ambigu.

#### Scenario: appId absent

- **WHEN** le catalogue ne fournit pas de binding Gatus vérifié
- **THEN** l'UI indique une preuve absente et n'invente pas de correspondance.
