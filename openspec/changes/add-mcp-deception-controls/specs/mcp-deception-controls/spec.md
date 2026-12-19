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
