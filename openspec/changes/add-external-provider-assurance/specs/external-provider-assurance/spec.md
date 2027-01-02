## ADDED Requirements

### Requirement: Independent public and authorized observations

Le système MUST séparer la disponibilité publique, l'accès machine et l'état
fournisseur, sans divulguer ni transmettre un secret à un autre projet.

#### Scenario: Anonymous rate limit

- **WHEN** la sonde publique Vercel répond 429 et le bypass autorisé répond 200
- **THEN** l'axe HTTP public reste en échec, l'accès machine est confirmé et
  aucune panne globale n'est déduite.

#### Scenario: Missing credentials or redirect

- **WHEN** le secret du projet manque, le DNS n'est pas vérifié ou la réponse redirige
- **THEN** l'accès machine reste non vérifié et aucun secret n'est envoyé à un
  autre domaine.

#### Scenario: Secondary observation deadline

- **WHEN** la sonde publique a répondu et le bypass ou Statuspage dépasse
  le budget de la vague
- **THEN** le système MUST conserver l'observation HTTP et toute autre
  preuve terminée, annuler les enrichissements non terminés et ne pas
  déclarer le bypass ou le fournisseur sain sans preuve.

### Requirement: Provider assurance separate from reachability

Le système MUST présenter les preuves contractuelles comme non vérifiées en
l'absence de documents applicables et le statut fournisseur avec son âge.

#### Scenario: Provider operational but public HTTP fails

- **WHEN** le fournisseur rapporte un état opérationnel et la sonde renvoie 429
- **THEN** le statut fournisseur et la sonde restent distincts et les SLA,
  RPO/RTO et obligations RGPD/DPA ne sont pas déclarés conformes.

### Requirement: Preserve Cloud evidence for the owner

Le système MUST conserver l'âge et les identités d'origine dans le relais
signé Cloud vers TrueNAS, sans créer de nouvelle boucle de polling.

#### Scenario: Rotating wave across Cloud replicas

- **WHEN** deux observations compatibles sont recueillies dans des vagues distinctes
- **THEN** le cache partagé conserve les observations encore fraîches et ne
  réutilise ni preuve bloquée ni autre révision ; TrueNAS affiche séparément
  HTTP et accès machine dans la vue OWNER.
