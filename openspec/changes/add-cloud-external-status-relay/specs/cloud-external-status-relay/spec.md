## ADDED Requirements

### Requirement: Lot de preuves WAN indépendant

FastAPI Cloud SHALL produire un lot borné des observations externes existantes, référencées par identité catalogue V2 et horodatage d'origine, sans intégrer d'observation relayée par TrueNAS ni sonder une cible privée.

#### Scenario: Santé locale et panne externe

- **WHEN** la sonde LAN confirme le service mais le snapshot externe constate une erreur HTTPS non attendue
- **THEN** les deux verdicts restent visibles et distincts, et le verdict externe reste en échec.

#### Scenario: Contrôle déclaré mais non observé

- **WHEN** Terraform déclare une politique Access ou un tunnel sans preuve du plan de contrôle ni du client
- **THEN** l'intention et le statut vérifié sont séparés ; l'UI n'affiche pas Enforced sur la seule déclaration.

### Requirement: Lecture sortante signée et isolée

TrueNAS SHALL récupérer le lot par HTTPS validé avec authentification machine dédiée en lecture seule, valider une signature et une audience propres à Cloud→TrueNAS, le schéma, la taille et la révision, et refuser le rejeu sans créer de route entrante TrueNAS.

#### Scenario: Lot usurpé ou incompatible

- **WHEN** la signature, l'audience, la révision, la fraîcheur ou l'identité catalogue n'est pas admissible
- **THEN** le lot est refusé, la dernière preuve valide conserve son horodatage et devient périmée sans fuite de données.

### Requirement: Comparaison et couverture des preuves

L'UI OWNER SHALL présenter les états, l'âge, la couverture et les écarts WAN/LAN séparément, avec des emplacements stables, et exposer chaque slot manquant par identité et raison bornée.

#### Scenario: Lot incomplet ou protection attendue

- **WHEN** une sonde n'est pas exécutée, expirée ou rencontre un refus attendu conformément à la politique
- **THEN** elle reste distincte d'une panne et ne gonfle ni la couverture fraîche ni le nombre de succès.

### Requirement: Budget et activation contrôlée

Le Relay inverse SHALL être désactivé par défaut, ne pas lancer de sonde supplémentaire par carte, ne pas déclencher de réveil Cloud à la lecture UI et ne pas altérer le Relay interne.

#### Scenario: Désactivation ou Cloud indisponible

- **WHEN** la fonctionnalité est désactivée ou le Cloud inaccessible
- **THEN** la santé locale est inchangée et la colonne WAN indique la preuve absente ou périmée.
