## ADDED Requirements

### Requirement: Scope DAST explicite
Le système SHALL attribuer à tout plan DAST un scanner, un profil, une cible
autorisée et un point d'observation ; le plan seul SHALL NOT constituer une
preuve d'exécution.

#### Scenario: Scan de bordure existant
- **WHEN** ZAP ou Nuclei utilise une cible externe autorisée
- **THEN** le chemin public existant est conservé sans exception WAF automatique

#### Scenario: Profil non autorisé
- **WHEN** la combinaison scanner, profil et cible ne figure pas au contrat
- **THEN** l'exécution est refusée sans requête réseau ni repli

### Requirement: Fixture interne jetable
Le profil applicatif interne SHALL être limité à une fixture synthétique isolée
et à une invocation workstation explicitement approuvée ; il SHALL NOT
transmettre de secrets Access de production ni lancer de scan depuis la CI.

#### Scenario: Préflight en réseau isolé
- **WHEN** la fixture approuvée est disponible
- **THEN** le runner vérifie le réseau interne, les membres, les montages,
  les ports et les routes avant le scan et revérifie l'identité du réseau

#### Scenario: Isolation inconnue ou modifiée
- **WHEN** une dépendance imprévue, une publication de port, un volume
  persistant, un réseau non isolé, une référence OpenAPI externe ou une
  modification d'identité est constatée
- **THEN** le scan est refusé avec un statut NOT_RUN sans repli public

### Requirement: Couverture distincte des findings
Le système SHALL conserver les alertes bloquantes, distinguer la réception
d'un rapport de sa complétude et séparer les preuves des deux profils.
Une couverture inconnue ou incomplète SHALL NOT être une preuve de clôture.

#### Scenario: Limitation de débit observée
- **WHEN** un rapport ZAP contient une réponse HTTP 429 dans les erreurs HTTP
- **THEN** le reçu indique rate_limited, retourne une sortie non nulle
  et conserve les alertes, sans conclure que Cloudflare en est la cause

#### Scenario: Rapport interne
- **WHEN** le scan interne produit un rapport
- **THEN** le résumé expurgé est conservé dans un répertoire privé distinct
  sans publication dans le flux DefectDojo externe

#### Scenario: Adaptateur en attente
- **WHEN** un plan Nuclei ou Strix interne est déclaré mais non exécuté
- **THEN** il reste NOT_RUN, sans findings, score, coût ou couverture inventés

### Requirement: Protection de la bordure
Le profil externe SHALL conserver les protections Cloudflare, Access, rate
limit et honeypot, en l'absence d'une décision séparée fondée sur des preuves.

#### Scenario: Exception proposée
- **WHEN** une recette nécessite une dérogation documentée
- **THEN** la configuration reste inchangée jusqu'à la revue d'une exception
  authentifiée, bornée, temporaire, réversible et ne couvrant pas le honeypot
