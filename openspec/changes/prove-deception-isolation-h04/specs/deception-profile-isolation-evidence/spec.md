## ADDED Requirements

### Requirement: Egress interdit

Le profil Deception SHALL démontrer egress deny-all et absence d'accès aux secrets, identités et datasets personnels.

#### Scenario: Exfiltration factice

- **WHEN** un scénario HP tente une connexion sortante non autorisée
- **THEN** le trafic est bloqué et aucune information privée n'est capturée.

### Requirement: Douze reçus HP

La recette H04 SHALL posséder un résultat PASS/FAIL/NOT_RUN par scénario HP-01 à HP-12, lié à SHA/image et rollback.

#### Scenario: Scénario non joué

- **WHEN** un scénario HP n'a pas de résultat observé
- **THEN** H04 reste BLOCKED malgré les tests Python déjà verts.

### Requirement: Autorisation MCP autonome

Le laboratoire SHALL refuser des ressources réelles et vérifier une identité/scopes synthétiques même si l'appel contourne LiteLLM.

#### Scenario: MCP direct sans scope

- **WHEN** un appel LAN utilise un client hors laboratoire
- **THEN** l'accès aux ressources synthétiques est refusé avant toute lecture.
