## ADDED Requirements

### Requirement: Quatre reçus cohérents

La réception H17 SHALL comparer Compose, Cloud/TrueNAS, Site Alban et OWNER sur une révision et un déploiement identiques.

#### Scenario: Divergence entre sources

- **WHEN** une source publie un autre catalogRevision ou une autre image
- **THEN** le statut de réception demeure NOT_RUN ou UNVERIFIED et V1 reste disponible.

### Requirement: Versions probantes

La comparaison SHALL distinguer version déclarée, version effectivement servie, politique LTS et preuve Renovate.

#### Scenario: Politique LTS non renseignée

- **WHEN** un service versionnable manque de politique LTS ou de politique éditeur alternative vérifiable
- **THEN** l'ancien axe LTS n'atteste aucune conformité et le nouveau verdict Release est rouge avec motif de politique manquante ; seul un hors-périmètre explicitement justifié peut être not_applicable.

### Requirement: Frontières OWNER

Le contrat SHALL conserver les refus anonymes et de mauvaise portée et une procédure de retour arrière.

#### Scenario: Requête non autorisée

- **WHEN** une session anonyme ou SERVICE non admise lit une preuve OWNER
- **THEN** la route répond 401/403 sans exposer de détails internes.

### Requirement: Capacité de télémétrie canonique

Le consommateur SHALL utiliser les capacités Gatus/Prometheus de la révision V2
vérifiée, sans inventaire parallèle de jobs ou appels par service.

#### Scenario: Métrique manquante
- **WHEN** la déclaration existe mais les échantillons sont absents ou périmés
- **THEN** l'UI indique une observation inconnue, distincte d'une sonde non configurée et d'un échec réel ; le scrape ne constitue pas une preuve de disponibilité applicative.

### Requirement: Identité upstream et politique de version Release (REL-01)

Le rapport OWNER des versions SHALL joindre, par entityRef et catalogRevision,
la version réellement observée, la version déclarée, la cible LTS ou la
politique éditeur explicitement sans LTS, et les releases officielles stables.
Le dépôt de déploiement ne constitue pas une preuve de dépôt upstream.

#### Scenario: Métadonnées correctes

- **WHEN** le catalogue identifie le produit, son upstream et sa politique de maintenance
- **THEN** le rapport compare les versions selon cette politique, conserve leurs sources et leur âge et expose séparément le drift.

#### Scenario: Dépôt de déploiement au lieu du projet

- **WHEN** le seul slug GitHub pointe vers Compose alors que le produit exécuté est un logiciel tiers
- **THEN** le rapport liste le mapping upstream manquant et ne compare pas le logiciel aux releases de Compose.

#### Scenario: Version ou support ambigu

- **WHEN** l'image observée n'a qu'un tag flottant, que le digest ne permet pas de résoudre la version, ou que la politique LTS est inconnue
- **THEN** aucun vert ni recommandation de downgrade ne sont produits.

#### Scenario: Projet sans LTS mais politique explicite

- **WHEN** le projet déclare une branche stable maintenue selon une politique officielle autre que LTS
- **THEN** la branche maintenue sert de référence et le détail mentionne l'absence de LTS, sans inventer une LTS.

### Requirement: Couverture FreshRSS Releases exhaustive

Le collecteur SHALL comparer tous les produits versionnables du catalogue aux
flux attendus, à l'OPML versionné et aux abonnements/collectes effectivement
observés dans FreshRSS, puis publier côté OWNER les écarts et la liste des
services concernés, sans dépendre de la classification LLM.

#### Scenario: Produit sans flux

- **WHEN** un service versionnable n'a pas de flux déclaré, qu'une URL attendue manque dans l'OPML ou que l'abonnement Releases n'est pas reçu dans FreshRSS
- **THEN** le rapport distingue le niveau manquant, signale le service en rouge et propose la correction producteur sans modifier les abonnements.

#### Scenario: Déduplication et silence normal

- **WHEN** plusieurs services utilisent le même produit et que son flux est collecté avec succès sans nouvelle publication GitHub
- **THEN** un seul flux est attendu, tous les services concernés restent couverts et l'absence d'article récent n'est pas une panne.

#### Scenario: Release non reçue ou source inaccessible

- **WHEN** une release stable observée côté GitHub manque après le délai de convergence, ou que la collecte, la pagination ou l'authentification RSS est incomplète
- **THEN** le rapport indique la divergence ou l'impossibilité de vérifier, jamais une couverture complète par défaut.

### Requirement: Correctifs de sécurité OpenCVE applicables

Le collecteur SHALL intégrer les notifications de vulnérabilités des produits
suivis par OpenCVE dans FreshRSS, distinctes du flux de releases d'OpenCVE,
et vérifier leur applicabilité à la version observée et la présence du
correctif par des données structurées et un avis vérifié.

#### Scenario: Patch critique applicable

- **WHEN** une notification critique OpenCVE et un avis de correctif applicable à la version réellement exécutée sont reçus, même si seule une mise à jour patch est nécessaire
- **THEN** la carte Release est violette si tous les contrôles requis sont fiables, avec la CVE, la version corrigée et la preuve.

#### Scenario: Déjà corrigé ou autre produit

- **WHEN** une notification concerne une autre version, un autre produit, ou une image dont le correctif est effectivement observé
- **THEN** elle ne déclenche pas de violet ; l'historique de l'avis et les autres contrôles restent disponibles.

#### Scenario: Vrai avis absent ou produit ambigu

- **WHEN** seul le flux GitHub Releases du projet OpenCVE existe, le flux d'avis ne fonctionne pas, le produit est ambigu, ou le correctif d'une CVE critique applicable n'est pas encore attesté
- **THEN** le slot est rouge avec la raison précise ; l'absence d'un patch vérifié ne supprime pas l'alerte critique.

### Requirement: Santé de Renovate et Dependabot

Le collecteur SHALL vérifier l'identité, l'exécution effective et récente et
la couverture des bots de mises à jour attendus pour chaque composant et
référencer uniquement les PR ouvertes dont le patch correspond à sa
dépendance et à la version cible.

#### Scenario: Absence de PR avec contrôles réussis

- **WHEN** la collecte exhaustive des PR et les scans des bots attendus ont réussi, et qu'aucune PR ne correspond
- **THEN** l'absence de PR est explicite et ne prouve à elle seule ni conformité LTS ni absence de correctif critique.

#### Scenario: Bot défaillant malgré une PR

- **WHEN** le dernier scan requis de Renovate ou Dependabot échoue, n'est pas reçu, a expiré, ou ne couvre pas le composant, même si une PR correcte existe
- **THEN** Release est rouge et le lien de la PR confirmée reste visible.

#### Scenario: Gestionnaire sans périmètre

- **WHEN** le catalogue démontre qu'un gestionnaire ne traite pas la dépendance et identifie l'autre gestionnaire applicable
- **THEN** ce gestionnaire est justifié N/A, et le verdict dépend des preuves des gestionnaires effectivement attendus.

### Requirement: Slot Release dans Observed protocol path

L'UI SHALL afficher dans chaque carte diagnostique, sous la phase Service
d'Observed protocol path, un slot Release accessible et stable,
indépendant du statut de disponibilité du service. Le backend SHALL
déterminer les couleurs avec précédence rouge, violet, orange, vert,
en conservant toutes les raisons, y compris les alertes critiques sous un
rouge. Un service hors périmètre explicitement justifié ou une vue non
autorisée peut rester neutre sans divulguer les données OWNER.

#### Scenario: Aucun changement majeur requis

- **WHEN** tous les contrôles attendus sont valides et frais, le runtime est maintenu et ne nécessite aucune migration majeure vers la cible attestée, et aucun correctif critique applicable n'est attendu
- **THEN** Release est vert ; un patch/minor non critique reste visible en détail.

#### Scenario: Migration majeure nécessaire

- **WHEN** la politique de version établit une migration majeure nécessaire vers la branche cible maintenue, sans urgence critique ni échec de surveillance
- **THEN** Release est orange et le détail montre les versions source et cible, sans recommander de downgrade.

#### Scenario: Échec et urgence concomitants

- **WHEN** une collecte requise échoue alors qu'un patch critique applicable a été confirmé
- **THEN** Release est rouge, la raison d'erreur et l'alerte critique restent toutes deux visibles et accessibles ; aucune couleur ne modifie les autres sondes.

#### Scenario: Liens et navigation

- **WHEN** un lien est disponible pour le produit et sa cible
- **THEN** le slot ouvre la PR Renovate vérifiée en priorité, sinon l'avis OpenCVE pour un correctif critique applicable, sinon la release GitHub officielle ou la source éditeur approuvée ; le détail conserve les PR Dependabot et les autres liens vérifiés. Sans lien sûr, le slot reste lisible et non navigable.

#### Scenario: Rotation et session

- **WHEN** le tableau se rafraîchit, change de filtre, rencontre une preuve périmée ou change de révision/session
- **THEN** le slot garde sa position et ses dimensions sur mobile/desktop, affiche l'âge de la dernière preuve, remplace le verdict par rouge à l'expiration requise et invalide les données OWNER au clear/logout/changement de révision ; aucun clignotement, accès réseau par carte ou réouverture de panneau.

### Requirement: Collecte bornée et vérifiable

Le système SHALL réutiliser le rapport, les caches et le relais signé
existants, isoler les accès OWNER et borner les collectes mutualisées,
sans requête privée directe depuis Cloud, import RSS, action sur un bot
ou upgrade automatique.

#### Scenario: Preuve manquante ou privée

- **WHEN** une collecte dépasse son budget, que sa source répond 401/403/429/5xx, que sa révision diffère ou que la vue est anonyme
- **THEN** une preuve incomplète n'est pas promue à vert ; les détails privés ne quittent pas la vue OWNER et aucune opération d'écriture n'est déclenchée.
