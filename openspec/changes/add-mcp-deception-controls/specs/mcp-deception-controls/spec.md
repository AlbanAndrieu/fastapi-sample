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

### Requirement: Autorisation indépendante du chemin

Le serveur MCP SHALL appliquer une autorisation scoped de test même si LiteLLM n'est pas sur le chemin.

#### Scenario: MCP direct autorisé
- **WHEN** une identité sans scope de laboratoire appelle une ressource synthétique
- **THEN** l'appel est refusé, indépendamment du profil ou du réseau LAN.
