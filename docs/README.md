# Documentation — FastAPI Sample

**Accès rapide par tâche**. Les pages actives contiennent le contrat et la prochaine action, jamais la transcription des PR. Les snapshots sont accessibles dans Git.

## Sources de vérité

| Question | Document |
| --- | --- |
| Qu'est-ce qui reste ouvert ? | [Roadmap d'ingénierie active](engineering-roadmap.md) — **une seule** liste de priorités |
| Un incident déjà rencontré ? | [Registre d'incidents](incidents.md) |
| État de preuve, public vs OWNER ? | [Modèle de diagnostics](platform-service-diagnostics-model.md) |
| Architecture des vues et du catalogue ? | [UI et topologie](api-ui-architecture.md), [handoff V2 Site Alban](site-architecture-catalog-handoff.md) |
| Standards de sécurité / continuité ? | [Guardrails](homelab-security-roadmap.md), [BIA](business-impact-analysis.md) |
| Décisions d'architecture ? | [ADR 0001 identité](adr-0001-workstation-identity-broker.md), [ADR 0002 Compose TrueNAS](adr-0002-truenas-compose-in-app-repo.md) |
| Agents, tests, scripts ? | [AGENTS.md](../AGENTS.md), [Playbook conditionnel](agent-execution-playbook.md), [scripts](../scripts/README.md) |

## Vue d'ensemble des composants

```mermaid
flowchart LR
  entry["server_all.py / nabla/main.py"] --> factory["nabla/app_factory.py"]
  factory --> api["Routes FastAPI : nabla/api/"]
  factory --> mcp["MCP /mcp : nabla/mcp/"]
  factory --> a2a["A2A /a2a : nabla/a2a_app.py"]
  factory --> life["Lifespan : nabla/lifespan.py"]
  api --> pg[("PostgreSQL : nabla/api/db/, alembic/")]
  life --> redis[("Redis : nabla/api/demo/socket/redis.py")]
  rt["compose.yml (TrueNAS)"] -.-> entry
  nc["nabla-compose apps/fastapi-sample"] -.-> rt
```

| Composant | Chemin | Rôle |
| --- | --- | --- |
| Point d'entrée | [server_all.py](../server_all.py), [nabla/main.py](../nabla/main.py) | Exporte `app` et `mcp` |
| Assemblage | [nabla/app_factory.py](../nabla/app_factory.py), [nabla/routes.py](../nabla/routes.py) | Routeurs, montages, options |
| API et UI `/api` | [nabla/api/](../nabla/api/) | Endpoints, santé, topologie ; voir [UI et topologie](api-ui-architecture.md) |
| MCP et A2A | [nabla/mcp/](../nabla/mcp/), [nabla/a2a_app.py](../nabla/a2a_app.py) | Outils agents sur `/mcp`, `/a2a` si activé |
| Cycle de vie | [nabla/lifespan.py](../nabla/lifespan.py) | Connexions Postgres et Redis au démarrage, pas à l'import |
| Données | [nabla/api/db/](../nabla/api/db/), [alembic/](../alembic/) | Modèles et migrations (`just db-upgrade`) |
| Runtime | [compose.yml](../compose.yml), [docker-compose.yaml](../docker-compose.yaml) | TrueNAS ([ADR 0002](adr-0002-truenas-compose-in-app-repo.md)) et local |

## Runbooks opérateur — entrée unique par sujet

| Situation | Runbook canonique |
| --- | --- |
| Accueil `/` : répartition des états, cache, mobile, OWNER | [Operations Overview](runbooks/home-operations-transition.md) |
| Les compteurs de services, sondes et checks ne concordent pas | [Couverture et provenance](runbooks/cloud-probe-evidence-coverage.md) |
| Session OWNER, navigateur Cloud/TrueNAS et recette sécurisée | [Acceptation OWNER](runbooks/fastapi-truenas-owner-acceptance-20261029.md) |
| Prometheus, Gatus, accès 401/403 et mesures | [Observabilité](runbooks/fastapi-observability-acceptance.md) |
| RSS absent, classification IA ou publication HMAC | [FreshRSS → IA → Cloud](runbooks/freshrss-ai-publication.md) |
| Après retrait de pfSense : Freebox et états retirés | [Freebox edge](runbooks/freebox-edge-cutover-20261121.md) |
| Endpoint `/api` gelé au réveil Cloud | [Réveil et gel UI](runbooks/fastapi-cloud-api-ui-freeze-20261026.md) |
| Scans DAST/SAST, attribution, SARIF et accès ZAP | [Pilote H13](h13-sast-pilot.md), [ZAP et Cloudflare Access](runbooks/zap-cloudflare-access.md), [preuves SAST](runbooks/sast-evidence-rollout.md) |
| Cache, exposition et entrées réseau | [Sondes externes](external-probe-cache-operations.md), [Ingress TrueNAS](truenas-public-ingress.md) |

Configuration et déploiement TrueNAS, secrets, Freebox et monitoring : [nabla-compose](https://github.com/AlbanAndrieu/nabla-compose), pas ce dépôt. Arbitrage inter-dépôts : [portefeuille Homelab](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md). Consommation des données dans Next.js : [nabla-site-alban](https://github.com/AlbanAndrieu/nabla-site-alban).

## Maintenance de la documentation et des agents

- **Roadmap** : seulement les prochains travaux, les propriétaires et la preuve de fin ; code fusionné ≠ déployé ≠ accepté.
- **Runbook** : commandes de diagnostic en lecture seule et résultats attendus, pas de chronologie répétée ni de secret en sortie.
- **Incident** : événements et déductions datés. Les vieux checklists vivent sous [backlog historique](engineering-backlog.md) ou dans des commits immuables.
- **Agent** : charger `AGENTS.md`, puis **un skill pertinent**, les sources/tests les plus proches et un seul extrait de roadmap, pas toute la documentation ; routeur `python3 scripts/agent-task-context.py --task auto`.
- **Validation** : `just ui-quick` ou test ciblé L1, `just docs-links` pour docs, puis gates L2/L3 sur checkout autorisé. Ne jamais marquer un test `NOT_RUN` comme passé.
- **Archives datées** : [réconciliation du 09/12](archive/2026-12-09/README.md) (états de passes, revue des priorités du 05/12).
- **Archives immuables** : [ancienne roadmap complète](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-roadmap.md), [ancien backlog](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/engineering-backlog.md), [ancien runbook d'accueil](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/runbooks/home-operations-transition.md).
