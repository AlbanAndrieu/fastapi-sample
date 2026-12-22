## ADDED Requirements

### Requirement: Enregistrement conditionnel

L'UI FastAPI SHALL enregistrer les outils WebMCP seulement si l'API WebMCP du navigateur est présente, et SHALL ne rien exécuter d'autre sinon.

#### Scenario: Navigateur sans WebMCP
- **WHEN** la page est chargée dans un navigateur sans API WebMCP
- **THEN** aucun outil n'est enregistré et aucune requête supplémentaire n'est émise.

### Requirement: Lecture anonyme des projections publiques

Chaque outil SHALL lire uniquement des routes publiques same-origin existantes, en lecture seule, avec `credentials: "omit"`.

#### Scenario: Session OWNER ouverte
- **WHEN** un outil est appelé dans un onglet où le propriétaire est authentifié
- **THEN** la réponse est identique à celle d'un visiteur anonyme et ne contient aucune donnée OWNER ou SERVICE.

### Requirement: Allowlist de champs

Chaque résultat SHALL être construit à partir d'une liste explicite de champs publics ; tout autre champ de la source SHALL être ignoré.

#### Scenario: Champ sensible ajouté à la source
- **WHEN** la route publique renvoie un champ hors allowlist (raison détaillée, sonde, chemin source, adresse LAN)
- **THEN** ce champ n'apparaît pas dans le résultat de l'outil.

### Requirement: Indisponibilité distincte d'une panne

Un refus ou une absence de la source SHALL être rapporté comme `unavailable`, jamais comme un service en panne.

#### Scenario: Route publique en 404
- **WHEN** la route source répond 401, 403 ou 404
- **THEN** l'outil retourne `unavailable` sans corps d'erreur ni état `down`.
