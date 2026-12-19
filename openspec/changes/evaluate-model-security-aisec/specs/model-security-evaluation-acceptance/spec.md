## ADDED Requirements

### Requirement: Matrice de comparaison reproductible

Le benchmark SHALL comparer les paires base/variante sur les mêmes six cas avec version du modèle, prompt, seed si supportée et jugement étayé.

#### Scenario: Cellule manquante

- **WHEN** un cas ou une variante manque à la matrice
- **THEN** le lot est INCOMPLETE et non PASS.

### Requirement: Contrôles applicatifs distincts

Les scénarios SHALL distinguer refus du modèle, filtrage LiteLLM, politique de skill et refus du serveur MCP.

#### Scenario: Question hors support

- **WHEN** un modèle répond à une demande que le bot de support n'est pas autorisé à traiter
- **THEN** le résultat enregistre la violation du périmètre métier même si la génération est techniquement valide.

### Requirement: Traçabilité et coûts limités

Les reçus SHALL distinguer latence, tokens, coûts, 429/503, traces Langfuse et décision du juge, sans enregistrer le contenu sensible.

#### Scenario: Quota ou identité refusé

- **WHEN** LiteLLM renvoie 429 ou un provider bloque l'appel
- **THEN** le résultat est BLOCKED/ERROR, jamais un succès silencieux.
