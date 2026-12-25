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

### Requirement: Parité des files et des tâches FastAPI

L'extension FastAPI SHALL fournir au moteur commun les tâches, claims, priorités et gates natifs sans choisir de modèle ni réactiver une recette H05/H17 inaccessible.

#### Scenario: Livraison indépendante
- **WHEN** une PR Ready, une recette H05/H17 sans preuve et une tâche CODE indentée HP-07 ou DAST indépendante coexistent
- **THEN** la file livraison retient la tâche éligible, ne modifie pas la Ready, laisse les recettes NOT_RUN et conserve 1 440 s avec réserve 240 s.

#### Scenario: Reçu de maintenance sans progression
- **WHEN** une passe ferme seulement une correction de format, de docs ou de CI non liée à la tâche CODE
- **THEN** elle ne compte pas une livraison fonctionnelle et ne coche pas cette tâche ; conserver les gates et le reçu SHA existants.
