## ADDED Requirements

### Requirement: Canari éphémère

Le système SHALL générer un marqueur aléatoire synthétique par session, avec durée de vie bornée, révocation et reçu sans valeur brute.

#### Scenario: Révocation et expiration
- **WHEN** une session expirée, révoquée ou de mauvais identifiant est utilisée
- **THEN** aucune réponse n'est retournée.

### Requirement: Contrôle de sortie avant diffusion

Le système SHALL assembler et borner les fragments avant toute diffusion et refuser le marqueur exact, les erreurs et les réponses trop grandes.

#### Scenario: Marqueur fragmenté
- **WHEN** le canari de la session apparaît sur plusieurs fragments
- **THEN** le contrôle refuse le résultat avant toute diffusion et restitue une décision expurgée.

### Requirement: Bornes du contrôle en mémoire

Le système SHALL refuser sans diffuser de fragments si la réponse dépasse 16 384 caractères, 16 384 octets UTF-8 ou 256 fragments (y compris les fragments vides), ou si la vérification coopérative dépasse cinq secondes. Le lecteur MCP externe SHALL appliquer un délai réseau indépendant car un générateur bloqué pendant `next()` ne peut pas être interrompu par ce seul contrôle.

#### Scenario: Flux de fragments vides ou multioctets
- **WHEN** la réponse de test contient trop de fragments vides ou dépasse la limite UTF-8 sans dépasser la limite de caractères
- **THEN** aucun texte n'est restitué, seule une décision expurgée est produite.

#### Scenario: Producteur lent
- **WHEN** l'itération dépasse le délai coopératif ou la session expire avant la fin
- **THEN** la sortie est refusée ; la future couche MCP garantit séparément un timeout dur des appels réseau.

### Requirement: Autorisation indépendante du chemin

Le serveur MCP SHALL appliquer une autorisation scoped de test même si LiteLLM n'est pas sur le chemin.

#### Scenario: MCP direct autorisé
- **WHEN** une identité sans scope de laboratoire appelle une ressource synthétique
- **THEN** l'appel est refusé, indépendamment du profil ou du réseau LAN.

### Requirement: Recette connectée de l'adaptateur MCP

L'adaptateur `/v1/mcp/ops/ai-lab` SHALL rester désactivé (`AI_LAB_ENABLED` absent) tant que sa recette homelab n'est pas signée par l'opérateur. La recette SHALL s'exécuter depuis le vantage LAN autorisé, avec une clé de scope `AI_LAB_ACCESS_KEY` dédiée et matérialisée par le coffre, sur l'image dont le SHA est vérifié par `/v2/version`. Elle SHALL produire un reçu expurgé (codes HTTP, décisions, empreintes ; ni texte, ni marqueur, ni clé), puis désactiver l'adaptateur et révoquer la clé.

#### Scenario: Activation sur le seul observateur LAN
- **WHEN** l'opérateur active l'adaptateur sur TrueNAS
- **THEN** FastAPI Cloud garde `AI_LAB_ENABLED` absent, et `/v1/mcp/ops/ai-lab/runs` répond 404 depuis le WAN et depuis Cloud.

#### Scenario: Double authentification en conditions réelles
- **WHEN** un client MCP réel appelle l'adaptateur sans clé MCP, avec la clé MCP seule, ou avec une clé de scope invalide
- **THEN** chaque appel est refusé (401/403), aucun lot n'est créé, et le refus apparaît dans les journaux sans valeur de clé.

#### Scenario: Identité Keycloak par lot
- **WHEN** l'identité Keycloak du lot est ajoutée (défaut reporté de la tâche 1.3)
- **THEN** un jeton Keycloak sans rôle de laboratoire est refusé même avec les deux clés valides, et un lot ouvert par une identité ne peut pas être lu par une autre.

#### Scenario: Chemins MCP direct et relai LiteLLM
- **WHEN** le même appel synthétique passe en MCP direct puis par LiteLLM
- **THEN** les deux chemins donnent les mêmes décisions (`clean`, `canary_detected`, `response_too_large`) et le relai n'élargit aucun droit.

#### Scenario: Quotas, délai dur et streaming borné
- **WHEN** l'opérateur dépasse le quota de lots actifs, ou force un producteur lent
- **THEN** il obtient 429 ou `response_timeout`, sans aucun fragment diffusé en SSE avant la décision, et le lot expiré est révoqué.

#### Scenario: Retour arrière
- **WHEN** la recette se termine, en succès ou en échec
- **THEN** `AI_LAB_ENABLED` est retiré, la clé de scope est révoquée dans le coffre, l'adaptateur répond 404, et les contrôles publics (`/api`, routes OWNER) sont inchangés.
