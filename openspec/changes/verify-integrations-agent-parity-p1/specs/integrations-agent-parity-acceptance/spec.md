## ADDED Requirements

### Requirement: Parité strictement démontrée

La migration PT-01 SHALL produire les mêmes statuts H05/H17 et les mêmes portes L1/L2/L3 entre CLI natif et pass-triage commun.

#### Scenario: Écart de résultat

- **WHEN** le moteur commun omet une gate ou traduit SKIPPED en PASS
- **THEN** le CLI natif reste source d'exécution et le remplacement est refusé.

### Requirement: Scopes minimaux pour intégrations

Les connecteurs SHALL n'accéder qu'aux opérations explicitement autorisées et ne jamais restituer clés, noms de secrets ou jetons.

#### Scenario: Droit excessif

- **WHEN** un MCP ou une GitHub App réclame un scope OWNER non justifié
- **THEN** l'intégration n'est pas acceptée.

### Requirement: Notification expurgée et bornée

Apprise/Slack et les rapports SHALL transporter statuts et identifiants de run seulement, avec limites de coûts et d'envoi.

#### Scenario: Échec de connecteur

- **WHEN** un appel Slack échoue ou une limite budgétaire est atteinte
- **THEN** l'échec est visible sans fuite de secrets ni relance non bornée.
