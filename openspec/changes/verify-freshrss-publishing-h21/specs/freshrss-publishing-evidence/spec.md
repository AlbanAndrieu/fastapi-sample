## ADDED Requirements

### Requirement: Publication authentifiée et récente

La publication SHALL exiger un lot GReader autorisé, une classification bornée, un prompt production et une signature HMAC valide.

#### Scenario: Publication expirée

- **WHEN** un article est hors TTL ou le lot n'a pas été signé
- **THEN** aucun contenu non vérifié n'est promu sur le site.

### Requirement: Chronologie sans doublon

Le producteur SHALL garantir un seul cron et distinguer un dimanche non exécuté d'une panne réelle.

#### Scenario: Deux producteurs actifs

- **WHEN** deux crons tentent de publier un même article
- **THEN** la réception signale doublon et suspend l'activation.

### Requirement: Visibilité minimale

Les API publiques SHALL ne livrer que les articles state=published valides et exclure les traces de prompts et résultats privés.

#### Scenario: Article non publié

- **WHEN** une entrée a state différent de published
- **THEN** le GET public l'exclut et n'expose aucun diagnostic privé.
