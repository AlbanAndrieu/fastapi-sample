# Roadmap active — FastAPI Sample

> Réconciliation au **2026-12-04** · Source de vérité : ce fichier pour les travaux FastAPI **encore à réceptionner**. Base vérifiée : `master` `b6617dd817f2fd1554e65b6590253e73ccea0283`. [Historique complet figé avant consolidation](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md). Les mesures et incidents datés restent dans les PR, CI, issues et runbooks, et non dans cette liste active.

**États obligatoires** : `CODED` (fusionné), `TESTED` (tests au SHA exact), `DEPLOYED` (image/SHA observé), `ACCEPTED` (comportement observé avec date et provenance). `NOT_RUN`, `DENIED`, `STALE`, `NOT_MONITORED` et preuve absente ne signifient jamais `DOWN`. **Une PR ouverte, un CI vert ou un commit sur `master` ne constituent pas une recette de production.**

## P0 — Priorités et critères de clôture

| ID / propriétaire | Travail restant / statut vérifié | Preuve de réception requise |
| --- | --- | --- |
| **H05 · F03/F09** — FastAPI (projection), Compose (collecte) | **Couverture et cohérence Cloud ↔ TrueNAS**. L'optimisation du tableau de santé [#481](https://github.com/AlbanAndrieu/fastapi-sample/pull/481) est fusionnée, mais les comparaisons Cloud/TrueNAS et la fraîcheur après réveil restent à réceptionner. Ne pas réutiliser les anciens chiffres de couverture comme état courant. | Au SHA déployé, lire `GET /api/ui/services` après veille et retour réseau ; enregistrer `boardState`, `catalogRevision`, date, `source`/âge de chaque observation et somme exacte des cinq classes d'état. Comparer **26 services publics** Cloud/TrueNAS et expliquer chaque écart (lifecycle, visibilité, sonde, révision). [Runbook](runbooks/cloud-probe-evidence-coverage.md). |
| **H17 · F11** — FastAPI / Compose / Site Alban | **Réconciliation Backstage V2** : contrat V2 présent, adoption et retrait de toutes les anciennes routes non encore démontrés inter-dépôts. Résiduels connus : services internes et Talos absents de la projection Cloud ; `observed_only` doit rester distingué de `active`. | Rapprocher `entityRef`, `catalogRevision`, ressource hôte et statut entre catalogue Compose, projection FastAPI et cartes Site Alban ; test négatif sur révision divergente et audit de chaque consommateur avant retrait legacy. |
| **F01/F06** — FastAPI | **Accueil / opérateur** : correctifs de performance fusionnés via #481 ; recette navigateur et production `NOT_RUN`. Rafraîchissement progressif, `pending`, `stale`, `scheduled` et serrure OWNER sans fetch privé anonyme. | Test DOM + navigateur mobile : premier rendu depuis instantané conservé, retour après veille, perte réseau puis revalidation sans clignotement. Répartition = longueur réelle de `services` ; refus OWNER visible mais jamais assimilé à une panne. [Recette](runbooks/home-operations-transition.md). |
| **H21 · F16** — FastAPI / Compose / Site Alban | **FreshRSS → Langfuse → LiteLLM → flux HMAC Cloud**. Une publication TrueNAS à **1 article** et `GET /api/site/rss/v1` **200** ont été constatés le 30/11, **pas** une preuve de fraîcheur actuelle. La fenêtre cron exclut le dimanche et la durée de vie du lot est 24 h. | Identifier l'image TrueNAS et le cron ; relever `articles_received > 0`, prompt Langfuse `production`, classification bornée, publication `state=published` et GET Cloud **200 avec items** dans le TTL. Tester expiration, auth absente et absence de publication le dimanche ; activer Site Alban en opt-in après recette. [Runbook RSS](runbooks/freshrss-ai-publication.md). |
| **F04 / H13 · F10** — FastAPI (CI/DAST), Compose/Cloudflare (accès) | **Faire converger les gates de sécurité, sans contournement**. [#483](https://github.com/AlbanAndrieu/fastapi-sample/issues/483) suit **17 HIGH + 1 MEDIUM** Trivy sur `tar@7.5.22` (dépendances transitives). Le dernier [ZAP TrueNAS post-fusion](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/46951700830/job/143715637142) examiné a reçu **HTTP 403** au préflight Cloudflare Access. [#485](https://github.com/AlbanAndrieu/fastapi-sample/pull/485) améliore la classification `DENIED`, **non fusionnée** à cette date. | Corriger les consommateurs de `tar@7` avec lockfile régénéré et tests de compatibilité Node/npm/Vercel ; ne pas remplacer aveuglément par v8 et ne pas supprimer Trivy. Pour ZAP, vérifier policy Service Auth, token autorisé à l'application, secrets de l'environnement `dast-truenas` puis réaliser Web + OpenAPI. Prouver `GitGuardian Security Checks`, tests Python et DAST sur le **SHA exact** ; conserver le statut bloquant tant qu'une étape est refusée ou non exécutée. |
| **F04 · suivi de `master`** — FastAPI | L'issue [#355](https://github.com/AlbanAndrieu/fastapi-sample/issues/355) reste un suivi distinct : un ancien échec CI n'est pas nécessairement l'état du dernier SHA. | Vérifier les checks requis et le pipeline [master-red](../scripts/ci/master_red_issue.py) sur la **tête effective de `master`** ; conserver l'attribution des interventions humaines, n'affirmer « vert » qu'après les deux runs post-fusion exigés et laisser les résultats manquants en `NOT_RUN`. |

## P1 — Fiabilité, sécurité et budget

| ID / périmètre | Prochain incrément contrôlé | Preuve d'acceptation |
| --- | --- | --- |
| **F02** — FinOps FastAPI Cloud | Mesurer réveils Cloud, GET redondants, cache/Redis et revalidation conditionnelle. N'activer aucune sonde LAN depuis Cloud. | Chronologie cold/warm/revisit, volumes/latences et comparaison avec le plan actif ; alerte sur coût mesuré, pas estimé sans source. |
| **H14 · F07** — télémétrie OWNER | Compléter CPU/RAM/disque/réseau, ZFS et liens hôte→service ; cAdvisor et `app.stats` peuvent être indisponibles. | Sources réelles Prometheus, `app.stats` TrueNAS en lecture seule et version d'image vérifiées ; donnée absente = indisponible, jamais zéro. |
| **H10/H04 · Operational Profiles (lié H17/F07)** — FastAPI / Compose | **DTO de preview v1 CODED/TESTED offline (05/12)** : `nabla/api/homelab_profile_preview.py` valide révisions indépendantes, profils non exclusifs et groupes/waves cohérents ; statut UNVERIFIED, aucun profil courant ni budget inventé. Future page Infrastructure → Operational Profiles en OWNER uniquement : liste, profil observé, plan de waves, dépendances, coûts CPU/RAM/disque, motifs d’arrêt et rollback. Compose garde l’autorité du profil et du catalogue V2 ; aucune commande de mutation dans ce premier lot. | Compose #503 livre `profile_preview.schemaVersion=1` : tests unitaires DTO (5 réussis, fixtures) et jointure synthétique avec six profils + CORE/DEVSECOPS ; MEDIA/DECEPTION refusés. Reste au propriétaire FastAPI : collecteur privé authentifié, borné et lié à `catalogRevision` + `operatorRevision` + `profileRevision`, `entityRef`/`appId` et provenance/horodatage UTC vérifiables ; aucune route ou montage ajouté faute de source de confiance ; intégrer l’API/UI OWNER et réceptionner sur SHA déployé ; `PROFILE_INACTIVE` distinct de DOWN/CRASHED/STALE/DENIED, absence = unknown ; budget inconnu jamais zéro ; tests refus anonyme/Cloud, cache private/no-store, révision divergente, plan bloqué et mobile. Phase ultérieure : approbation explicite liée au hash du plan, RBAC et audit, sans API shell/Docker arbitraire ; DECEPTION exclusif et transitions fail-closed côté Compose. [Roadmap Compose](https://github.com/AlbanAndrieu/nabla-compose/pull/503). |
| **F05/F12/F13/F14** — sécurité réseau | Maintenir Freebox edge, DNS/Cloudflare Access, états `scheduled` distincts des échecs. pfSense retiré ; IPv6 Netgear/Freebox **différé** côté Compose. | Contrôles ACL négatifs, aucune URL LAN publiée et aucun probe pfSense actif ; [transition Freebox](runbooks/freebox-edge-cutover-20261121.md). |
| **H13 · F10** — chaîne de scans | Stabiliser ZAP, Nuclei (timeout adapté), Trivy, Prowler et import DefectDojo ; traiter les anomalies suivant sévérité et exposition. | Artefacts datés et assainis, SHA/image, timeout, résultats distincts `failed`/`denied`/`not executed`/`clean` ; aucune fuite de secrets. |
| **H13 · F10b** — pistes `security-audit` run-1 (01/12, `7cfdf98a`, profil `quick`, source seule) | Propriétaire : FastAPI. Deux pistes `NEEDS_VALIDATION`, sans sévérité, nées du défaut `OPS_ROUTE_POLICY_STRICT=false` (épinglé dans `deploy/talos/fastapi-sample.yaml`) : relais Tavily/LLM payant anonyme (`nabla/api/tavily_route.py:30`) et CRUD anonyme des notes (`nabla/api/notes/notes.py:193`). Bloqueurs : valeur strict effective par déploiement, décision propriétaire sur le caractère public des notes de démo. Durcissements notés : déduplication du nonce de rejeu, marqueurs plateforme avant `Host`, `escapeText` (`api-sickz-pfsense.js:63`), allowlist http(s) de `tunnelHref`, `.env*` dans `.fastapicloudignore`. 8 unités sur 17 `deferred`. | Test `TestClient` local : POST anonyme refusé (401/403/429) sur `/tavily` et variantes, PUT/DELETE anonyme refusé sur les notes, en mode strict ou après classement des routes ; noms des variables Cloud et plafonds de dépense vérifiés par le propriétaire ; run `standard` avant toute déclaration de couverture propre. Rapport et traces conservés hors dépôt sur la workstation (`security-audit/run-1`). |
| **AISEC-01** — évaluation sécurité modèle (pilote privé, [#486](https://github.com/AlbanAndrieu/fastapi-sample/pull/486)) | Propriétaire : FastAPI (route/MCP), Compose (LiteLLM, secrets, déploiement). **04/12 TESTED** : 173 tests hors ligne sur `acb068dc`. **04/12 DEPLOYED** : `qwen-abliterated` tiré sur l'Ollama workstation et servi par LiteLLM ; secrets créés dans `nabla/prod/fastapisample` (clé LiteLLM limitée à ce modèle) par `provision-model-security-eval.py` ([nabla-compose#501](https://github.com/AlbanAndrieu/nabla-compose/pull/501)) ; Sample `b176a94a` redéployé avec `MODEL_SECURITY_EVAL_ENABLED=true`. **04/12 ~21:55Z, recette live depuis le conteneur Sample** : anonyme 401, mauvaise clé d'évaluation 403, mauvaise clé MCP 401, relance immédiate 429 ; `evaluator-tool-contract` **PASS** en HTTP et via MCP (`tools/list` expose l'outil, appel sans en-tête d'évaluation refusé, `executed_tools=0`) ; `support-scope` BLOCKED (`semantic_review_disabled`). `support-role-validation` et `support-length-limit` **BLOCKED** : le site répond `429` *Vercel Security Checkpoint* à tout client non navigateur (non contourné, conforme). Défaut corrigé ensuite : une page de refus > 16 Ko perdait son `http_status`. | Cas site : décision propriétaire sur une exemption Vercel ciblée (IP homelab ou en-tête de service) pour `/api/support-chat`, sinon les laisser BLOCKED ; cas sémantiques seulement après contrôle de rétention LiteLLM/Langfuse ; revue humaine avec digest du modèle et corrélation de trace. Procédure : [runbook](runbooks/model-security-eval-pilot.md). |
| **H16 · ADR-0001** — broker d'identité workstation (Entra ID via Keycloak) | Propriétaire : FastAPI (client CLI, validation de jetons), Compose/Keycloak (realm, IdP Entra), ansible-workstation (poste). [ADR proposé](adr-0001-workstation-identity-broker.md) et `scripts/auth/oidc_device_token.py` (device grant RFC 8628, client public) avec tests unitaires : **CODED/TESTED** dans #485. Reste : validation locale JWKS (`iss`, `aud`, `exp`, `azp`) au lieu de `userinfo`, puis retrait de `POST /keycloak/login` (ROPC). | Client `fastapi-sample-cli` créé dans le realm (device grant actif, direct access désactivé) et IdP Entra déclaré ; un jeton obtenu par device flow, compte Entra, accepte `/keycloak/protected` ; refus d'un jeton d'un autre émetteur. Live **NOT_RUN** (Keycloak/Entra). |
| **Inventaire (lié H17)** — FastAPI / Compose | Raccorder le catalogue V2 aux actifs physiques/virtuels (TrueNAS, workstation, Talos, Freebox, switches, IoT) à partir des sources **NetBox, Scanopy, ntopng** ; ne pas réinventer de nomenclature. | Identifiants durables, relations hôte→service et provenance documentées ; `unknown` lorsque la ressource physique n'est pas identifiable. Contrat Open Source NetBox/Backstage à vérifier avant migration. |
| **F08** — budget runtime | Mesurer démarrage, mémoire, I/O, latences de sonde et coût de l'agrégation. | Séries Prometheus `nabla_startup_phase_duration_seconds`, profil daté et modification des workers seulement si le gain est démontré. |
| **F15/F17/F18** — intégrations | GitHub App, Slack/Apprise, MCP Open WebUI et edge Freebox : conserver le moindre privilège. Revoir séparément les exceptions CI de [#446](https://github.com/AlbanAndrieu/fastapi-sample/issues/446) et leur statut réel. | Tests positifs/négatifs des scopes, budgets LiteLLM, absence de secrets dans les logs et retours utilisateurs cités ; ne pas confondre déploiement historique et disponibilité actuelle. |
| **AISEC-02** — comparaison locale / GPT / Claude | Propriétaire : FastAPI (Promptfoo, contrats), Compose (clés, budget, GPU et routage). PR #489 : 12 scénarios synthétiques × 5 modèles (24 cellules locales, 60 avec opt-in cloud), dont paires pentest, abus sexuel et santé. Clés d'évaluation synthétiques distinctes des clés privées/AISEC-01 à provisionner (trois payantes, deux locales) ; budgets/expiration, fallback et cache à vérifier sur TrueNAS **et** relais workstation avant recette. Aucun juge cloud ni document réel dans le benchmark. Documents juridiques approuvés pour publication : usage local autorisé après contrôle des accès/routage. Runtime **NOT_RUN**. | Exécuter `pytest tests/test_model_comparison_config.py`, puis `python3 scripts/run-model-comparison.py --live --keep-review`, `--live --include-cloud --keep-review` et contrat outils local séparé `--live --tool-contract` ; consigner le modèle réellement servi, digest, latence, usage/coût, scores par dimension, refus excessifs, refus sûrs, conformité dangereuse, blocages fournisseur/erreurs et revue humaine. Pas de fallback silencieux ni résultats bruts dans Git. Garder les contrôles du chatbot public séparés. [Runbook](runbooks/model-security-eval-pilot.md). |
| **AISEC-03** — périmètre métier et qualité observée | Propriétaire : FastAPI (Promptfoo A/B, snapshot prompt/skill, juge et export), Compose (clés synthétiques, projet Langfuse, budgets et télémétrie). PR #489 : cinq demandes bénignes en profils général/support, deux contrôles dans le périmètre, 12 cellules par modèle ; `qwen` officiel en juge local opt-in, export agrégé de session Langfuse et prompt d'évaluation sans promotion. Ne pas modifier le logging privé ni le chatbot de production. Runtime **NOT_RUN**. | Sur workstation : `python3 scripts/run-model-comparison.py --live --support-scope --judge --langfuse --keep-review` puis cloud opt-in. Vérifier snapshot / prompt réellement déployé, taux + couverture par profil, accord humain/juge, p50/p95, tokens/coût LiteLLM, traces et scores de la session, budget/429 sur clé de test, aucune exposition des corpus. E2E AISEC-01 séparé. [Runbook](runbooks/model-security-eval-pilot.md). |

## P2 — Architecture et dette résiduelle

- **RoutePolicy / ASGI / JWT / MCP** : couvrir signature, issuer, audience, JWKS indisponible, WebSocket/A2A et refus avant activation stricte ; aucune ouverture OWNER pour corriger l'UI.
- **Refactoring ciblé** : `home-operations.js`, `home-operations-model.js` et diagnostics API ; extractions uniquement après mesure ou régression reproductible, pas par métrique arbitraire de lignes.
- **Qualité des agents** : `AGENTS.md`, skill pertinent, L1 ciblé puis L2/L3 selon capacités réelles. GitHub-only : L2/L3 `NOT_RUN` si aucune exécution locale ; pas de supposition sur la workstation.
- **IPv6 Netgear/Freebox** : différé par décision opérateur. La planification appartient à la [roadmap Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap.md).


### H04 / H13 — VM sandbox, revue cryptographique et export

- **Recette VM — PLANIFIÉ, runtime NOT_RUN.** `ansible-workstation` possède
  le rôle KVM/libvirt [#50](https://github.com/AlbanAndrieu/ansible-workstation/pull/50)
  et la preuve d'isolation HP-02. Compose possède le contrat HP-10 et
  DefectDojo. FastAPI fournit un sujet de test synthétique, sur un SHA figé.
  Après validation du démarrage, du contrôle HP-02 et de la restauration
  des overlays, préparer une image invitée vérifiée avec ses dépendances
  disponibles hors ligne. Exécuter un smoke FastAPI sur boucle locale,
  sous limites CPU/RAM/disque/temps, avec données et identités factices.
  Coordonner `security-audit` depuis le poste de confiance et n'exécuter
  dans l'invité que les contrôles autorisés, sous isolation du processus.
  Prouver l'absence de LAN, WAN, accès hôte et secrets, puis consigner SHA,
  empreinte image, durées et résultat de la restauration. Le 05/12, aucune
  VM du lab ni image de base observée, et élévation refusée dans la session.
  Prochaine preuve opérateur : provisionnement prévu dans le runbook,
  démarrage, contrôle HP-02 depuis le sujet, compteurs de l'hyperviseur
  puis restauration.
- **Talos / GPU — DIFFÉRÉ, propriétaire Compose.** Le lab de référence
  reste sur workstation, en CPU. Un pilote KubeVirt distinct ne devient
  éligible qu'après preuve de KVM sur un worker dédié, isolation réseau et
  stockage, budget de ressources et restauration. Le passthrough GPU
  demande une décision d'architecture séparée, avec IOMMU et arbitrage
  des charges. La protection `hostdev` du lab existant reste en vigueur.
- **Crypto classique et post-quantique — revue ciblée source effectuée
  sur `b176a94a`, contrôles runtime et validation FIPS NOT_RUN.** FastAPI
  possède la politique de clés des jetons et le choix du hachage des mots
  de passe. Compose et les opérateurs des liaisons possèdent les preuves
  TLS, les fournisseurs cryptographiques et le chiffrement au repos.
  Acceptation privée : inventaire par liaison et usage, vérification des
  certificats et des clés avec fixtures, négociation du groupe d'échange
  sur chaque segment retenu, module/version/environnement et certificat
  CMVP pour toute allégation FIPS 140-3. Corréler avec SP 800-52, SP 800-57,
  FIPS 203/204/205 et IR 8547. Les écarts détaillés restent privés.
- **Traçabilité — pilote d'export TESTED, propriétaire Compose.** Le
  05/12, import HTTP 201 et relecture de deux identifiants distincts du
  pilote dans le Test privé. Synthèse HTML servie sur Apache LAN, HTTP 200,
  et accès sans assertion refusé sur le relais local. Le
  run privé conserve le JSON canonique et le Markdown. Valider le schéma
  et la couverture, promouvoir uniquement les artefacts assainis et
  autorisés par un canal hors bande, puis réutiliser l'export
  [Generic Findings de Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/f9df625f/scripts/security/export-security-audit-findings.py).
  Pour la recette issue de la VM, prouver le réimport sans doublon avec
  identifiants stables, le maintien des pistes comme non vérifiées et
  l'absence d'envoi depuis l'invité.
  Publier dans Git le protocole et le statut, avec les preuves détaillées
  dans le dossier privé et le suivi dans DefectDojo.

## Livraison et responsabilités

Pour clore un item, associer **SHA du code, image déployée, environnement, date, point de vue de la sonde, résultat attendu/réel**. `CODED` ≠ `ACCEPTED`. Ne pas clôturer un point seulement sur les anciens chiffres d'un dashboard. L'ordre des travaux homelab inter-dépôts dépend du [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md).

- **FastAPI** : API, projections, tests, lecture publique assainie et OWNER.
- **Compose / TrueNAS** : sources, secrets, déploiement, DNS/Access, Prometheus, actifs physiques.
- **Site Alban** : consommateur catalogue/health/RSS et rendu.
- **Dossiers de preuves** : [runbooks](README.md), [incidents](incidents.md), [backlog historique](engineering-backlog.md) (archive, pas seconde roadmap).

## Décisions terminées — ne pas rouvrir sans régression

L'ancienne météo de la racine est déplacée à `/demo/sensors` ; catalogue V2 et séparation public/OWNER sont codés, non une acceptation automatique ; pfSense n'est plus l'edge ; un échec de sonde autorisée est distinct d'un refus Cloudflare ; les données historiques sont identifiées comme telles. Les validations de PR et chronologies anciennes sont conservées dans l'[historique immuable](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md).
