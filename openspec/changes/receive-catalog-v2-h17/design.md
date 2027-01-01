# Conception — Réception inter-dépôts Backstage V2 — H17/F11

## Responsabilités et dépendances

Compose déclare, FastAPI vérifie et projette, Site Alban affiche, OWNER réceptionne.

H05 accepté ; images Cloud et TrueNAS, Compose et Site relevés au même déploiement.

## Décisions

1. Lier chaque reçu au catalogRevision, entityRef, image/digest, horodatage UTC, environnement et ressource hôte.
2. Distinguer versions déclarées, images observées, cible LTS et éventuelles PR Renovate ; absence n'implique pas conformité.

## Sécurité et non-objectifs

Pas de retrait V1, d'upgrade automatique ni de succès inventé pour une cible LTS absente.

Le code et une CI verte ne prouvent pas le déploiement. Chaque reçu conserve environnement, SHA/image, heure UTC, point de vue, résultat attendu/réel et rollback ; `NOT_RUN`, `DENIED`, `SKIPPED` ne sont pas `PASS`.

## Retour arrière

Garder les services et contrats existants tant que les reçus sont incomplets. Les changements de configuration et migrations runtime exigent une décision du propriétaire du dépôt concerné ; aucune activation implicite dans cette PR.

## REL-01 — Surveillance des releases (31/12/2026)

### Sources et rapprochement

- L'identité canonique est `entityRef` + `catalogRevision` + composant logiciel
  exact (image, package ou firmware) ; un même produit peut alimenter plusieurs
  services. Pour une carte multi-images, garder un verdict par composant, puis
  agréger sur le plus urgent selon la précédence ci-dessous.
- Compose complète le contrat V2 `x-nabla.releasePolicy` : conserver
  `ltsProduct` et déclarer la source upstream officielle, la stratégie de
  version/lifecycle (SemVer, CalVer, version éditeur), le flux de releases
  officiel, l'identité de produit OpenCVE (vendor/product/CPE ou alias vérifié)
  et les gestionnaires d'upgrade attendus avec dépôt, manifest et dépendance.
  Les noms de champs additionnels sont à convenir avec le producteur avant la
  réception du schéma. Les annotations `github.com/project-slug` et
  `backstage.io/source-location` peuvent référencer **le dépôt de déploiement**
  et ne suffisent donc pas à identifier le projet upstream.
- Réutiliser `nabla/api/service_version_drift.py` et
  `GET /api/homelab/versions` (OWNER) ; ne pas créer de catalogue concurrent.
  Résoudre les tags/digests observés, garder le drift catalogue séparé. Pour
  GitHub, consulter les releases officielles publiées, stables et non draft ;
  comparer la branche supportée et les versions dans l'ordre de la politique
  éditeur, jamais par tri lexical ni par titre d'article. S'il n'y a pas de
  GitHub upstream, demander une source éditeur équivalente explicitement
  déclarée ; ne pas inventer d'URL GitHub. Si aucune LTS n'est publiée, une
  politique éditeur explicite de dernière branche stable maintenue est
  acceptable. Une politique absente/inconnue n'est pas « sans LTS ».
- Collecteur 4.3 : la source déclarée par Compose (#923) est
  `metadata.annotations["albandrieu.com/upstream-release-feed"]` ; elle ne
  vaut ni association multi-composants ni politique de support. Le branchement
  4.6 reçoit le mapping par composant vérifié, sa politique cible et sa révision.
  GitHub : endpoint REST Releases déduit exclusivement du flux `releases.atom`,
  3 pages de 30, tags publiés non draft/non prerelease, liens repo/tag exacts.
  Garage et PostgreSQL : deux flux RSS éditeurs autorisés explicitement,
  respectivement SemVer et politique vendor ; version extraite uniquement du
  lien canonique, jamais du titre. Le format réel et la couverture de leur
  historique restent à réceptionner en 4.8. L'absence d'une des deux versions
  dans un historique tronqué est une erreur, pas une preuve d'absence.
  Les versions observée et cible doivent toutes deux être publiées ; la
  sélection de la cible maintenue reste à la politique lifecycle, pas à
  l'ordre des articles/requêtes. Pas de redirection ni d'URL arbitraire,
  token GitHub dédié uniquement à `api.github.com`, XML durci (`defusedxml`),
  corps ≤ 2 Mio. Cache par source/stratégie (6 h positives, 5 min erreurs,
  256 entrées), lot ≤ 24 requêtes/12 s, plafond GitHub 40/h sans token ou
  240/h avec token **par processus** ; les quotas globaux multi-process
  et la mutualisation du rapport signé seront réceptionnés en 4.6/4.8.
  Un dépassement de budget ou une erreur API ne réutilise pas un succès expiré.
- FreshRSS : rapprocher la couverture attendue issue du catalogue, le manifeste
  OPML versionné et les abonnements de la catégorie Releases effectivement
  reçus via GReader. Vérifier la dernière collecte réussie par flux et comparer
  les événements release (repo + tag canonique + URL) à GitHub. Un flux sans
  nouvelle release peut être sain ; un flux non collecté, absent, invalide ou
  en retard sur GitHub après le délai de convergence documenté est en erreur.
  Rapporter services/produits attendus, couverts, manquants, ambigus,
  non vérifiables et exclusions justifiées ; dédupliquer par flux canonique,
  mais conserver la liste des services impactés.
- OpenCVE : distinguer les releases **du logiciel OpenCVE** de ses notifications
  de vulnérabilités suivies. Recevoir ces dernières dans FreshRSS (catégorie
  Alertes sécurité ou sous-catégorie OpenCVE dédiée), via un flux d'avis
  officiel authentifié si disponible, sinon un adaptateur privé lecture seule
  des notifications/API OpenCVE vers RSS/Atom, à réaliser côté Compose.
  N'annoncer aucune URL de flux native non vérifiée. Le verdict est
  déterministe, fondé sur l'identifiant CVE, le produit exact, les plages
  affectées, la version réellement exécutée, la criticité et le correctif
  disponible attestés (avis éditeur si nécessaire). « Critique » signifie
  criticité CRITICAL provenant d'une source de confiance (ou score CVSS
  attesté ≥ 9,0 selon le référentiel utilisé), et non un titre RSS. Une CVE critique sans
  correctif reste une alerte explicite, sans prétendre qu'un patch existe ;
  une nouvelle release non liée à une vulnérabilité critique ne devient pas
  violette. Une fois la version corrigée observée, réévaluer.
- Collecteur 4.4 : réutiliser le client GReader et son compte dédié : inventaire
  `subscription/list` (catégorie exacte Releases), puis uniquement les
  `stream/contents/feed/<id numérique>` de cet inventaire, 16 flux/lot,
  100 items/flux, délai total 12 s, rotation des flux et priorité aux alertes.
  Ne jamais contacter les URL des abonnements ni interpréter les titres/HTML.
  La liste GReader n'expose pas la date du dernier refresh réussi : le reçu
  producteur versionné `FeedRefreshProof` doit identifier le flux, la révision,
  l'état, les dates de contrôle/dernière collecte réussie et la rétention
  effectivement couverte. Fenêtre de corrélation 7 jours, délai de convergence
  6 h (à vérifier contre la cadence réelle) ; une release reçue se reconnaît
  à son URL canonique repo/tag (y compris casse GitHub). Une collecte fraîche
  silencieuse peut être correcte ; absence de reçu, historique upstream
  GitHub tronqué ou divergence non vérifiable restent rouges. Les flux non
  échantillonnés ne sont pas déclarés sains : la mutualisation/rotation
  persistée est à raccorder au rapport 4.6.
- OpenCVE : `OpenCVEReceipt` doit porter révision, produit, version exécutée,
  URL du flux d'avis configuré (distinct du logiciel), fraîcheur ≤ 1 h, état,
  complétude effective et avis structurés (CVE, criticité, applicabilité exacte,
  correctif vérifié). Un avis applicable est corrélé à son lien OpenCVE dans
  le flux reçu ; les avis critiques attestés restent visibles sous un rouge
  en cas de panne RSS/collecte. Aucune évaluation des plages depuis les titres :
  le digest RSS Compose #923 n'atteste ni l’applicabilité ni la complétude.
  Son enrichissement producteur et l'authentification du reçu restent 4.8,
  le transport privé et l’agrégation 4.6 ; aucun endpoint LAN activé ici.
- Renovate et Dependabot : vérifier leurs derniers scans/updates réellement
  exécutés, frais, réussis et couvrant le manifeste/configuration de la
  dépendance. Préserver la preuve Renovate existante (PR ouverte, patch
  d'image exact, API complète, dernier run et étapes réelles), l'étendre aux
  autres manifests et à Dependabot. Ne pas prendre le workflow d'auto-merge
  pour une collecte. Un bot non prévu pour un service est N/A **justifié** ;
  un bot attendu sans preuve, désactivé, en échec, bloqué par authentification,
  quota prolongé ou couverture partielle est une erreur. Distinguer quota
  normal/approbation différée documentés et quota empêchant la couverture.
  Ne pas inventer une PR ni conclure à l'absence de mise à jour sur une liste
  incomplète. Une PR doit correspondre au composant, fichier et version cible.

### Verdict unique, indépendant de la disponibilité

Le slot est une mesure de maintenance et de fiabilité de la surveillance,
jamais un verdict HTTP/UP/DOWN. Ordre de précédence lorsque plusieurs causes
coexistent :

| État du slot | Condition |
| --- | --- |
| Rouge `fail` | Contrôle obligatoire en erreur, source attendue absente, périmée ou invérifiable, données/identité/version insuffisantes, bot attendu défaillant ou couverture FreshRSS manquante. |
| Violet `critical` | Notification OpenCVE critique, applicable à la version observée, avec correctif disponible ; chaîne vérifiée. |
| Orange `warn` | Mise à niveau vers une branche LTS/maintenue plus récente exigeant un changement majeur selon la politique éditeur (pas de downgrade automatique). |
| Vert `ok` | Toutes les preuves requises sont valides et fraîches ; aucune migration majeure requise vers une branche maintenue et aucun patch critique applicable. Les minor/patch non critiques restent visibles en détail. |
| Neutre `not_applicable` | Service explicitement hors périmètre (retiré, non versionnable, politique justifiée) ou vue non autorisée ; jamais utilisé pour masquer une preuve obligatoire manquante. |

En cas d'erreur simultanée à un patch critique, le rouge indique la chaîne
défaillante comme demandé ; conserver l'alerte critique et son lien dans le
détail, sans la masquer ni l'acquitter. Un service EOL sans cible majeure
vérifiable, une version flottante ou une politique contradictoire ne peut pas
être vert. Un EOL avec migration vers une majeure prouvée est orange (ou
violet/rouge selon la précédence). Une CVE critique affectant le runtime mais
sans patch disponible est rouge pour suivi incomplet/action manuelle, avec
motif distinct d'une panne de collecte.

Exemples synthétiques : produit SemVer 2.x → LTS cible 3.x, si politique cible
validée → orange ; 3.8.1 → 3.8.2 non critique, même branche
maintenue → vert ; CVE critique fixée par 3.8.2 applicable →
violet ; flux OpenCVE indisponible ou PRs non vérifiables → rouge. Ces exemples
ne constituent pas des observations du homelab ni des recommandations de
version éditeur.

### Contrat de calcul v1 (4.2)

Le module `nabla/api/service_release_evidence.py` accepte des preuves
normalisées par composant, produit exact, entityRef, révision et horodatage.
Il distingue la politique éditeur explicitement sans LTS de l'inconnu,
SemVer stable de CalVer/version éditeur (changement majeur explicitement
attesté pour ces dernières), absence de PR de panne de scan, et conserve
les avis critiques même sous un verdict rouge. L'agrégation conserve les
preuves/verdicts des composants. Les bornes initiales sont 15 min pour le
runtime, 24 h pour upstream/lifecycle/FreshRSS/bots, 1 h pour OpenCVE ;
4.3–4.6 devront les raccorder aux cadences collecteurs effectivement déclarées.
Le contrat n'effectue aucun appel ni écriture. Collecteurs et DTO existants
restent inchangés jusqu'aux tâches suivantes.

### Projection et coût

- Étendre le DTO OWNER existant de manière additive : verdict Release,
  raisons (codes stables), version observée/déclarée/cible, sources et âge par
  axe, notifications critiques applicables, PRs vérifiées et couverture RSS.
  Produire un rapport agrégé des écarts RSS et de la santé des bots. Réutiliser
  les caches et le relais signé, indexés par révision et identité ; ne pas
  dériver le verdict du DOM ou d'une chaîne RSS.
- UI : `nabla/api/assets/api-health-ui-probe-grid.js`, phase Service, slot
  stable Release (icône paquet, label et état textuel accessibles) ; données
  partagées avec le panneau Versions. Liens dans un nouvel onglet :
  PR Renovate pertinente, sinon avis OpenCVE si correctif critique applicable
  (également en cas d'erreur concomitante), sinon release GitHub officielle
  vérifiée ou source éditeur approuvée. Le détail montre également les PR
  Dependabot pertinentes et les autres liens vérifiés ; si aucune source sûre,
  conserver le slot sans lien et son diagnostic, jamais un lien inventé.
- Un seul lot par révision, cache partagé/Redis, rafraîchissement hors rendu
  borné (cible releases/LTS/abonnements ≤ 24 h, notifications critiques ≤ 1 h,
  observation runtime selon la fraîcheur existante, bots selon leur cadence
  configurée ; seuils testables et explicites). Respecter le budget et les
  rate limits GitHub ; une collecte incomplète ne crée pas de faux négatifs.
  Cloud ne joint pas le LAN ; recevoir uniquement un résultat signé minimal
  du collecteur autorisé si nécessaire. Authentification OWNER inchangée,
  aucun secret, URL privée, corps d'avis non fiable ou PR interne dans l'API
  publique. Pas d'appel par carte, ni appel LLM, ni scan agressif. Conserver
  sans clignotement la dernière preuve datée pendant une rotation ; une
  preuve expirée/erreur explicite affiche rouge et le dernier état historique
  séparément. Purger sur logout, clear explicite ou changement de révision.
- Aucun import FreshRSS, création d'abonnement, upgrade, merge ou déploiement
  automatique dans ce chantier ; les écarts alimentent une PR producteur
  revue. Réutiliser les contrôles d'URL autorisées, timeouts, redirections
  refusées, pagination bornée et secrets existants, sans exposer de secrets.

### État initial vérifié dans Git (pas en production)

- FastAPI `84b33090b6f55700494a8c750a55a0f61f789e6f` : instantané froid V2,
  révision `sha256:664731256f9fc04cda77d03a60661e30d5948a802c874c7a5d30d4ef2879da1`,
  245 entités, 154 avec runtime. Sur 92 déclarées actives et liées à un
  runtime, 18 ont `releasePolicy.ltsProduct` (74 sans ce champ), 44 ont un
  `github.com/project-slug` pointant sur Compose et 48 aucun slug. Le
  snapshot ne contient pas de mapping upstream Release explicite dans
  `releasePolicy`. Ces chiffres ne sont pas un inventaire runtime exhaustif.
- Compose `bbfbcb72b86b0748aa3b7ae22ddd6a9470cf42e6`, [OPML Releases](https://github.com/AlbanAndrieu/nabla-compose/blob/bbfbcb72b86b0748aa3b7ae22ddd6a9470cf42e6/config/freshrss/opml/releases.opml)
  (blob Git `85d3746d30f3a5645410e09e9cbaf6befb1b132e`) :
  20 flux GitHub Releases. Manquent notamment des entrées dédiées Keycloak,
  Grafana, Prometheus, Redis, Garage, NetBox et DefectDojo (services actifs
  dans le snapshot froid). Le rapprochement exhaustif doit utiliser les
  mappings upstream explicites, pas un décompte d'entités vs flux.
- [OPML Alertes sécurité](https://github.com/AlbanAndrieu/nabla-compose/blob/bbfbcb72b86b0748aa3b7ae22ddd6a9470cf42e6/config/freshrss/opml/security-alerts.opml)
  (blob Git `7e3a1a5ade5094de21fba9ddc1628257b9c9c0eb`) contient
  `https://github.com/opencve/opencve/releases.atom` : ce flux annonce les
  versions d'OpenCVE lui-même, pas les CVE des produits surveillés.
- Abonnements réels, collecte des flux, criticité/applicabilité des CVE,
  exécution des bots, projection des cartes Cloud/TrueNAS : **NOT_RUN**
  (accès privé hors périmètre de cette passe).
