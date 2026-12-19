## ADDED Requirements

### Requirement: Preuves natives multiples

Le reçu CTEM SHALL vérifier deux scans autorisés indépendants et des exports SARIF OASIS validés pour les outils attendus.

#### Scenario: Second scan absent

- **WHEN** un rapport manque ou une tâche ZAP/Nuclei/Trivy/Prowler est SKIPPED
- **THEN** le reçu reste NOT_RUN, jamais ACCEPTED.

### Requirement: Déduplication et réouverture

Le cycle DefectDojo SHALL prouver l'import, la déduplication et la réouverture sur empreintes stables.

#### Scenario: Finding absent

- **WHEN** un second scan omet une vulnérabilité antérieure
- **THEN** aucune fermeture automatique n'est déduite de l'absence.

### Requirement: ACL et crypto

La projection SHALL refuser les accès OWNER/SERVICE non autorisés et distinguer audit TLS/SSH/PQC exécuté d'un audit inconnu.

#### Scenario: Sonde crypto absente

- **WHEN** aucune mesure cryptographique fraiche n'existe
- **THEN** l'état est UNKNOWN/NOT_RUN et non « compatible post-quantique ».
