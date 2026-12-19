## ADDED Requirements

### Requirement: Restauration HAOS réelle

H19 SHALL justifier versions OS/Core/Supervisor, sauvegarde restaurée, reboot et rollback sur runtime identifié.

#### Scenario: Backup non restauré

- **WHEN** une sauvegarde existe mais aucune restauration n'a été validée
- **THEN** H19 demeure NOT_RUN et aucune installation n'est relancée.

### Requirement: App TrueNAS legacy inactive

L'ancienne App Home Assistant SHALL rester inactive après maintenance et reboot.

#### Scenario: App legacy réactivée

- **WHEN** un reboot réactive le runtime obsolète
- **THEN** la réception échoue et Compose corrige le profil.

### Requirement: Relations IoT vérifiées

H18 SHALL fournir des identifiants durables et des relations hôte→service→appareil sans inventer un lien absent.

#### Scenario: Relation manquante

- **WHEN** NetBox ou Scanopy ne confirme pas une identité d'appareil
- **THEN** FastAPI affiche une absence de preuve plutôt qu'une relation fictive.
