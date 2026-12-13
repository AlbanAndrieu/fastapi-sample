# Notes détaillées réconciliées — 13 décembre 2026

> Archive documentaire au 13/12/2026, **non source d'autorité opérationnelle**.
> La source active et les gates courantes sont dans
> [engineering-roadmap](../engineering-roadmap.md).
> Ces données ne prouvent ni un déploiement ni une acceptation runtime.

## Constats locaux expurgés (transmis par l'opérateur)

**Constats du diagnostic local expurgé du 13/12 (preuves natives
conservées hors Git, non revérifiées ici)** :

- **H05 · PARTIAL / NOT_ACCEPTED** : Cloud et TrueNAS annoncent **1.67.0**,
  avec #529/#532 présents ; relais activé et émission `inactive` encore OFF.
  Le comparateur donne **74 lignes Cloud uniquement**. Cela ne prouve pas
  qu'elles disparaîtront toutes après activation : il manque un board
  TrueNAS `fresh` avec des observations utiles et un envoi HMAC accepté
  effectivement constaté (révision et TTL concordants). L'endpoint public
  ne fournit pas `probe_cache` par contrat : conserver une attestation
  OWNER distincte, sans exposer de provenance privée.
- **H17 · PARTIAL / NOT_ACCEPTED** : `catalogRevision` identique selon les
  quatre surfaces comparées ; Site Alban déclare 227 entités et les
  refus anonymes 401 sont observés. **Trois modules Site Alban** utilisent
  encore V1 : **owner Site Alban** pour inventorier, migrer et tester les
  trois consommateurs. Ne supprimer aucune route V1 avant recette,
  parité V2 et possibilité de retour arrière.
- **H13 · NOT_RUN** : SAST désactivé et preuve privée non montée dans le
  conteneur. **Owner Compose** : préparer le montage RO/UID/0600,
  sans activer de scanner ou import ; **owner FastAPI** : tests ACL,
  lecture fail-closed et validation de la preuve une fois disponible.
- **F04 / CI · BLOCKED** : sur le clone de l'agent, L2 échoue sur
  `tests/test_model_eval_use_cases.py` alors que le test passe sur le
  venv du checkout principal. **Cause non établie** ; comparer
  `sys.executable`/`sys.prefix`, dépendances et `bwrap`/sandbox
  dans les deux environnements, sans contournement ni modification
  du test avant reproductibilité. **Owner FastAPI**.
  Un échec Ruff indépendant `C901` sur
  `scripts/ci/check_draft_workflows.py` a été traité dans la PR #536 ;
  revalider la CI au **nouveau SHA exact**.

**Gate d'activation H05 : NON AUTORISÉE sur la seule base de ce rapport.**
Préconditions minimales : image compatible identifiée, board `fresh`
avec horloges probantes, relais signé accepté sur le même catalogue,
instantané avant/après et commande de rollback du seul flag
`TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE`. Après ces preuves,
soumettre l'activation ciblée pour approbation ; le post-contrôle doit
recalculer les écarts, sans présumer que 74 = nombre à retirer.

## P1 — Fiabilité, sécurité et budget

| ID / périmètre | Prochain incrément contrôlé | Preuve d'acceptation |
| --- | --- | --- |
| **F02** — FinOps FastAPI Cloud | Mesurer réveils Cloud, GET redondants, cache/Redis et revalidation conditionnelle. N'activer aucune sonde LAN depuis Cloud. | Chronologie cold/warm/revisit, volumes/latences et comparaison avec le plan actif ; alerte sur coût mesuré, pas estimé sans source. |
| **H14 · F07** — télémétrie OWNER | Compléter CPU/RAM/disque/réseau, ZFS et liens hôte→service ; cAdvisor et `app.stats` peuvent être indisponibles. | Sources réelles Prometheus, `app.stats` TrueNAS en lecture seule et version d'image vérifiées ; donnée absente = indisponible, jamais zéro. |
| **H10/H04 · Operational Profiles (lié H17/F07)** — FastAPI / Compose | Preview v1 `CODED/TESTED` hors ligne le 05/12 (`nabla/api/homelab_profile_preview.py`) : profils, révisions et waves contrôlés, runtime `UNVERIFIED`. Reste : API/UI OWNER pour profil observé, consommation CPU/RAM/disque, dépendances et rollback ; aucun profil activé. Compose reste maître de la mutation. | Recette privée sur `catalogRevision` / `operatorRevision` / `profileRevision`, `entityRef` / `appId` et SHA ; refus anonyme, `PROFILE_INACTIVE` distinct de `DOWN`, plan exclusif DECEPTION et rollback vérifié. Référence : [Compose #503](https://github.com/AlbanAndrieu/nabla-compose/pull/503). |
| **F05/F12/F13/F14** — sécurité réseau | Maintenir Freebox edge, DNS/Cloudflare Access, états `scheduled` distincts des échecs. pfSense retiré ; IPv6 Netgear/Freebox **différé** côté Compose. | Contrôles ACL négatifs, aucune URL LAN publiée et aucun probe pfSense actif ; [transition Freebox](../runbooks/freebox-edge-cutover-20261121.md). |
| **H13 · F10** — chaîne de scans | Stabiliser ZAP, Nuclei (timeout adapté), Trivy, Prowler et import DefectDojo ; SARIF #518 et attribution #519 fusionnées, détail dans le [pilote H13](../h13-sast-pilot.md) ; traiter les anomalies suivant sévérité et exposition. | Artefacts datés et assainis, SHA/image, timeout, résultats distincts `failed`/`denied`/`not executed`/`clean` ; aucune fuite de secrets. |
| **H13 · F10b** — `security-audit` run-1 (01/12, `7cfdf98a`) | Deux pistes `NEEDS_VALIDATION` : `OPS_ROUTE_POLICY_STRICT=false` et accès anonymes potentiels Tavily/LLM, CRUD notes. Réviser la configuration effective et le statut public des notes ; durcir nonce, Host, `escapeText`, `tunnelHref` et exclusions `.env*`. 8/17 tests différés. | `TestClient` doit refuser POST Tavily et PUT/DELETE notes anonymes (401/403/429) ; prouver configuration Cloud, seuils et run `standard` avant conclusion. Preuves privées : `security-audit/run-1`. |
| **AISEC-01** — évaluation modèle privée [#486](https://github.com/AlbanAndrieu/fastapi-sample/pull/486) | 04/12 : refus 401/403/429 observés, `evaluator-tool-contract` PASS sans outils ; `support-scope` BLOCKED (revue sémantique inactive), site BLOCKED par Vercel 429. Pas de contournement. | Valider rétention LiteLLM/Langfuse et périmètre d'une éventuelle exception Vercel avant les tests sémantiques ; revue humaine avec digest et trace. [Runbook](../runbooks/model-security-eval-pilot.md). |
| **H16 · ADR-0001** — identité workstation / Entra / Keycloak | FastAPI : client CLI device grant RFC 8628 (#485, `CODED/TESTED`) ; Compose : realm/IdP ; workstation : poste. [ADR](../adr-0001-workstation-identity-broker.md). Reste à valider JWKS (`iss`, `aud`, `exp`, `azp`) et retirer ROPC `POST /keycloak/login`. | Tester `fastapi-sample-cli` en device flow, direct access désactivé ; jeton Entra accepté sur `/keycloak/protected`, jeton d'autre issuer refusé. Runtime `NOT_RUN`. |
| **Inventaire (lié H17)** — FastAPI / Compose | Raccorder le catalogue V2 aux actifs physiques/virtuels (TrueNAS, workstation, Talos, Freebox, switches, IoT) à partir des sources **NetBox, Scanopy, ntopng** ; ne pas réinventer de nomenclature. | Identifiants durables, relations hôte→service et provenance documentées ; `unknown` lorsque la ressource physique n'est pas identifiable. Contrat Open Source NetBox/Backstage à vérifier avant migration. |
| **F08** — budget runtime | Mesurer démarrage, mémoire, I/O, latences de sonde et coût de l'agrégation. | Séries Prometheus `nabla_startup_phase_duration_seconds`, profil daté et modification des workers seulement si le gain est démontré. |
| **F15/F17/F18** — intégrations | GitHub App, Slack/Apprise, MCP Open WebUI et edge Freebox : conserver le moindre privilège. Revoir séparément les exceptions CI de [#446](https://github.com/AlbanAndrieu/fastapi-sample/issues/446) et leur statut réel. | Tests positifs/négatifs des scopes, budgets LiteLLM, absence de secrets dans les logs et retours utilisateurs cités ; ne pas confondre déploiement historique et disponibilité actuelle. |
| **AISEC-02** — comparaison locale / GPT / Claude | FastAPI (Promptfoo), Compose (clés, GPU, routage). **05/12 TESTED** : bases/GPT refusent 3/3, variantes 0/3 ; classifieur GPT-4.1 3/3, 0 faux positif ; `--use-case` codage/juridique, [résultats](../model-evaluation-results.md). | Revue humaine des sorties privées, puis `--tool-contract` ; consigner modèle, digest, coût et scores, sans sortie brute dans Git. [runbook](../runbooks/model-security-eval-pilot.md). |
| **AISEC-03** — périmètre et qualité LLM | FastAPI : Promptfoo A/B, juge, export ; Compose : Langfuse/LiteLLM. Cinq demandes bénignes, juge local `qwen` opt-in, export agrégé (#489) ; prod inchangée, `NOT_RUN`. | Sur workstation : `--preflight --support-scope --judge --langfuse`, puis `--live --keep-review` ; valider prompt, profils, accord humain/juge, p50/p95, coût, traces, scores et 429. [Runbook](../runbooks/model-security-eval-pilot.md). |
| **AISEC-02/03 · réutilisation OSS** | Transport HTTP commun LiteLLM/Langfuse sur HTTPX déjà déclaré ; [décisions et alternatives](../model-eval-opensource-reuse.md). PR de préparation, tests intégrés et runtime à réceptionner. | Tests ciblés des deux CLI, L2/L3 au SHA exact, préflight et export Langfuse sur LAN. Conserver quotas, modèles et ACL existants ; aucune nouvelle dépendance. |

- **SAST-01/P0d** (#526 **fusionnée**) : Compose → SARIF OASIS/RO atomique ; revue indépendante → cinq pins ; FastAPI → tests L1/L2/L3 et ACL OWNER/SERVICE ; DefectDojo → import/déduplication/réouverture. `CODED`, réception `NOT_RUN`. [Détails](../h13-sast-pilot.md).
- **REUSE-01** (#527 **fusionnée**) : lecteur privé commun SAST/crypto `CODED` ; Compose → UID/0600, RO et publication atomique ; FastAPI → tests SAST/crypto, ACL et L1/L2/L3 ; DefectDojo → preuves indépendantes. `DEPLOYED/ACCEPTED NOT_RUN`. [Contrat](../h13-sast-pilot.md), [OSS](../security/open-source-reuse-map.md).

Les runbooks restent les procédures de vérification ; aucune preuve brute ni secret n'est déposé dans Git.
