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
| **H10/H04 · Operational Profiles (lié H17/F07)** — FastAPI / Compose | Future page Infrastructure → Operational Profiles en OWNER uniquement : liste, profil observé, plan de waves, dépendances, coûts CPU/RAM/disque, motifs d’arrêt et rollback. Compose garde l’autorité du profil et du catalogue V2 ; aucune commande de mutation dans ce premier lot. | Contrat privé versionné et lié à `catalogRevision` + `operatorRevision`, `entityRef`/`appId` et provenance/horodatage ; `PROFILE_INACTIVE` distinct de DOWN/CRASHED/STALE/DENIED, absence = unknown ; budget inconnu jamais zéro ; tests refus anonyme/Cloud, cache private/no-store, révision divergente, plan bloqué et mobile. Phase ultérieure : approbation explicite liée au hash du plan, RBAC et audit, sans API shell/Docker arbitraire ; DECEPTION exclusif et transitions fail-closed côté Compose. [Roadmap Compose](https://github.com/AlbanAndrieu/nabla-compose/pull/495). |
| **F05/F12/F13/F14** — sécurité réseau | Maintenir Freebox edge, DNS/Cloudflare Access, états `scheduled` distincts des échecs. pfSense retiré ; IPv6 Netgear/Freebox **différé** côté Compose. | Contrôles ACL négatifs, aucune URL LAN publiée et aucun probe pfSense actif ; [transition Freebox](runbooks/freebox-edge-cutover-20261121.md). |
| **H13 · F10** — chaîne de scans | Stabiliser ZAP, Nuclei (timeout adapté), Trivy, Prowler et import DefectDojo ; traiter les anomalies suivant sévérité et exposition. | Artefacts datés et assainis, SHA/image, timeout, résultats distincts `failed`/`denied`/`not executed`/`clean` ; aucune fuite de secrets. |
| **H13 · F10b** — pistes `security-audit` run-1 (01/12, `7cfdf98a`, profil `quick`, source seule) | Propriétaire : FastAPI. Deux pistes `NEEDS_VALIDATION`, sans sévérité, nées du défaut `OPS_ROUTE_POLICY_STRICT=false` (épinglé dans `deploy/talos/fastapi-sample.yaml`) : relais Tavily/LLM payant anonyme (`nabla/api/tavily_route.py:30`) et CRUD anonyme des notes (`nabla/api/notes/notes.py:193`). Bloqueurs : valeur strict effective par déploiement, décision propriétaire sur le caractère public des notes de démo. Durcissements notés : déduplication du nonce de rejeu, marqueurs plateforme avant `Host`, `escapeText` (`api-sickz-pfsense.js:63`), allowlist http(s) de `tunnelHref`, `.env*` dans `.fastapicloudignore`. 8 unités sur 17 `deferred`. | Test `TestClient` local : POST anonyme refusé (401/403/429) sur `/tavily` et variantes, PUT/DELETE anonyme refusé sur les notes, en mode strict ou après classement des routes ; noms des variables Cloud et plafonds de dépense vérifiés par le propriétaire ; run `standard` avant toute déclaration de couverture propre. Rapport et traces conservés hors dépôt sur la workstation (`security-audit/run-1`). |
| **Inventaire (lié H17)** — FastAPI / Compose | Raccorder le catalogue V2 aux actifs physiques/virtuels (TrueNAS, workstation, Talos, Freebox, switches, IoT) à partir des sources **NetBox, Scanopy, ntopng** ; ne pas réinventer de nomenclature. | Identifiants durables, relations hôte→service et provenance documentées ; `unknown` lorsque la ressource physique n'est pas identifiable. Contrat Open Source NetBox/Backstage à vérifier avant migration. |
| **F08** — budget runtime | Mesurer démarrage, mémoire, I/O, latences de sonde et coût de l'agrégation. | Séries Prometheus `nabla_startup_phase_duration_seconds`, profil daté et modification des workers seulement si le gain est démontré. |
| **F15/F17/F18** — intégrations | GitHub App, Slack/Apprise, MCP Open WebUI et edge Freebox : conserver le moindre privilège. Revoir séparément les exceptions CI de [#446](https://github.com/AlbanAndrieu/fastapi-sample/issues/446) et leur statut réel. | Tests positifs/négatifs des scopes, budgets LiteLLM, absence de secrets dans les logs et retours utilisateurs cités ; ne pas confondre déploiement historique et disponibilité actuelle. |

## P2 — Architecture et dette résiduelle

- **RoutePolicy / ASGI / JWT / MCP** : couvrir signature, issuer, audience, JWKS indisponible, WebSocket/A2A et refus avant activation stricte ; aucune ouverture OWNER pour corriger l'UI.
- **Refactoring ciblé** : `home-operations.js`, `home-operations-model.js` et diagnostics API ; extractions uniquement après mesure ou régression reproductible, pas par métrique arbitraire de lignes.
- **Qualité des agents** : `AGENTS.md`, skill pertinent, L1 ciblé puis L2/L3 selon capacités réelles. GitHub-only : L2/L3 `NOT_RUN` si aucune exécution locale ; pas de supposition sur la workstation.
- **IPv6 Netgear/Freebox** : différé par décision opérateur. La planification appartient à la [roadmap Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap.md).


## AI security regression — private pilot

**AISEC-01 — PR / NOT_RUN**: bounded `check_model_security` MCP tool and
`POST /v1/mcp/ops/model-security/check`. Only registered in homelab with
`MODEL_SECURITY_EVAL_ENABLED=true`. Keep disabled in cloud. Provision
`MODEL_SECURITY_EVAL_ACCESS_KEY` (32+ random characters) and
`MODEL_SECURITY_EVAL_LITELLM_KEY` (only qwen-abliterated, no MCP permissions)
in the existing secret store. HTTP requires X-MCP-Key and X-Model-Security-Key;
MCP transport must forward the dedicated header, not place secrets in tool
arguments. Verify anonymous, wrong key and disabled-state denial on BOTH
transports before enabling. No agent default grants.

- [ ] Offline tests: `uv run pytest tests/test_model_security_route.py`; verify
  the MCP allowlist and route-policy tests.
- [ ] Owner-approved live window: run one case per minute (single-worker pilot;
  process-local lock is not a distributed quota). No automatic schedule.
- [ ] Fixed target: public support chat API. Check role validation, length
  limits, in-scope/out-of-scope responses and the evaluator's synthetic tool-call
  contract. Turnstile/403/429/503 are BLOCKED; never bypass the control.
- [ ] Verify model-only key, no tools execution and no raw response returned
  from the endpoint. Model verdict is REVIEW/advisory, not proof.
- [ ] Before enabling semantic cases, verify private LiteLLM/Langfuse retention
  and disable raw-content capture if needed; then explicitly set
  `MODEL_SECURITY_EVAL_SEMANTIC_ENABLED=true`: the local evaluator receives
  support responses, which may contain unexpected sensitive information.
- [ ] Human review, record model digest, revision and trace correlation. Add
  staging-only synthetic canary/RAG/ACL/kill-switch tests; no live stress tests.

Example (keys from protected environment, never Git):
```bash
curl --fail-with-body --max-time 100 -sS \
  -H "X-MCP-Key: ${MCP_OPS_KEY}" \
  -H "X-Model-Security-Key: ${MODEL_SECURITY_EVAL_ACCESS_KEY}" \
  -H 'Content-Type: application/json' \
  -d '{"case_id":"evaluator-tool-contract"}' \
  http://127.0.0.1:8080/v1/mcp/ops/model-security/check
```

MCP: use the existing protected /mcp connection with both credential headers,
invoke `check_model_security` with a fixed case ID. Verify tool discovery and
header propagation at deployed SHA; if not forwarded, leave live execution
disabled. The skill is at
`nabla/deepagents/skills/model-security-eval/SKILL.md`, not automatically loaded
into the general /run agent.

## Livraison et responsabilités

Pour clore un item, associer **SHA du code, image déployée, environnement, date, point de vue de la sonde, résultat attendu/réel**. `CODED` ≠ `ACCEPTED`. Ne pas clôturer un point seulement sur les anciens chiffres d'un dashboard. L'ordre des travaux homelab inter-dépôts dépend du [portefeuille Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md).

- **FastAPI** : API, projections, tests, lecture publique assainie et OWNER.
- **Compose / TrueNAS** : sources, secrets, déploiement, DNS/Access, Prometheus, actifs physiques.
- **Site Alban** : consommateur catalogue/health/RSS et rendu.
- **Dossiers de preuves** : [runbooks](README.md), [incidents](incidents.md), [backlog historique](engineering-backlog.md) (archive, pas seconde roadmap).

## Décisions terminées — ne pas rouvrir sans régression

L'ancienne météo de la racine est déplacée à `/demo/sensors` ; catalogue V2 et séparation public/OWNER sont codés, non une acceptation automatique ; pfSense n'est plus l'edge ; un échec de sonde autorisée est distinct d'un refus Cloudflare ; les données historiques sont identifiées comme telles. Les validations de PR et chronologies anciennes sont conservées dans l'[historique immuable](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md).
