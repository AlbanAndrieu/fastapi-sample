# Arbitrage des priorités FastAPI / Homelab — 5 décembre 2026

> **ORDRE INTER-DÉPÔTS ACTÉ — Compose #522 fusionnée.** Le backlog actif FastAPI reste exclusivement [`engineering-roadmap.md`](../../engineering-roadmap.md) et le portefeuille transversal H01–H21 reste exclusivement dans [Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/roadmap-portfolio.md). Cette note conserve les variantes historiques sans modifier les rangs ni les réceptions canoniques. Ordre retenu dans Compose #522 : **H17 → H05 → H13 → H10 → H04 → H19 → H18** (Deception Lab avant domotique).
>
> Source de réconciliation : `fastapi-sample/master`, [FastAPI #500](https://github.com/AlbanAndrieu/fastapi-sample/pull/500), [#501](https://github.com/AlbanAndrieu/fastapi-sample/pull/501), [Compose #522 fusionnée](https://github.com/AlbanAndrieu/nabla-compose/pull/522), [Site Alban homelab roadmap](https://github.com/AlbanAndrieu/nabla-site-alban/blob/master/docs/homelab-roadmap.md). Aucune nouvelle observation LAN ou recette de déploiement n'est revendiquée ici.

## Acquis / blocages à ne pas confondre

- **H17 (P0) :** le site a supprimé ses lecteurs V1 (Site #301/#329 fusionnées). FastAPI possède les projections V2 ; sa [PR #501](https://github.com/AlbanAndrieu/fastapi-sample/pull/501) ajoute une garde de jointure sur `catalogRevision` (PR ouverte ; tests du dépôt et runtime `NOT_RUN`). Le retrait des producteurs/exportations V1 Compose et la parité sur les SHAs effectivement déployés sont **non reçus**. Une ressource `observed_only` n'est pas `active`.
- **H13 (P0) :** classification `DENIED` du préflight ZAP [FastAPI #485](https://github.com/AlbanAndrieu/fastapi-sample/pull/485) **fusionnée le 04/12**, mais un 403 Cloudflare Access n'est ni un scan DAST réussi ni une vulnérabilité applicative. Le pipeline CycloneDX → Dependency-Track → DefectDojo (ACK, Findings, réimport dédupliqué) n'a pas de recette globale prouvée. Le suivi Trivy `tar@7` [#483](https://github.com/AlbanAndrieu/fastapi-sample/issues/483) doit être vérifié au SHA courant avant de réaffirmer le nombre de vulnérabilités.
- **H05 (P0) :** [FastAPI #500](https://github.com/AlbanAndrieu/fastapi-sample/pull/500) reste **Draft**, correctif de comparaison d'inventaires par noms publics ; les huit tests ciblés déclarés en environnement isolé ne valent pas L2/L3 ni recette. `/api/ui/services` ne publie pas `entityRef` ; **ne pas** l'utiliser comme source d'identité canonique H17. Comparer les noms uniquement pour l'audit public H05 ; joindre les entités via `entityRef` dans les contrats V2 OWNER/SERVICE.
- **H21 (P1/stabilisation) :** publication FreshRSS du 30/11 historique ; durée de vie 24 h et cron hors dimanche. Divergence **à instruire** : catalogue/cron déclarent FreshRSS 24/7 mais un journal du 05/12 documente son arrêt en journée. Ne corriger aucun cron sur une hypothèse non vérifiée.
- **H19/H10 (P1/stabilisation) :** HAOS VM et arrêt Ollama TrueNAS déjà observés dans les journaux Compose du 04–05/12 ; onboarding/sauvegarde/reboot HAOS, persistance du déport GPU, budget mémoire et profils TrueNAS/DECEPTION **non acceptés**. Une App `STOPPED` n'est pas la preuve d'une isolation de données.

## Choix de séquence à arbitrer

| Option | Ordre global proposé | Bénéfice | Gate / coût d'opportunité |
| --- | --- | --- | --- |
| **A — Ancienne proposition (non retenue)** | **H17 → H13 → H05**, H18 en parallèle | Clôturer les contrats et la sécurité inter-dépôts déjà codés | Quatre reçus privés sur SHAs déployés, contrôle de frontière OWNER/SERVICE, imports CTEM autorisés ; préflight H05 en lecture seule nécessaire à H17 |
| **B — Fiabilité des états d'abord** | **H05 → H17 → H13**, H18 en parallèle | Accélérer la correction des faux DOWN/UP et de la fraîcheur | Reporter une partie de CTEM ; nécessite les mêmes points de vue Cloud/TrueNAS autorisés |
| **D — Durcissement / Deception Lab** | **H04 + H10 → H13 → H17** | Préparer isolation, egress et retrait d'accès aux données sensibles | Inventaire/app bindings, démonstration de refus et sauvegarde ; activation DECEPTION interdite avant garde-fous et décision séparée |
| **C — HomeLab / domotique** | **H19 → H18 → H10**, puis P0 | Terminer HAOS, inventaire physique/IoT, mesurer la workstation | Report des gates H17/H13/H05 ; onboarding/backup/rollback requis, aucune mutation alarme |

L'ordre arrêté dans [Compose #522](https://github.com/AlbanAndrieu/nabla-compose/pull/522) est **H17 → H05 → H13 → H10 → H04 → H19 → H18** ; ces quatre options restent pour l'historique de l'arbitrage et ne constituent pas une seconde roadmap. Une vérification passive H05 peut préparer H17 sans présumer de recette. Au 05/12, FastAPI master est publié en 1.57.0 (`fee00665`), sans preuve de déploiement homelab.

## Premier lot FastAPI selon l'ordre H17 → H05 → H13

1. **Préflight H05 de H17, en lecture seule :** relever `catalogRevision`, `boardState`, dates, image/SHA et distribution des cinq états des deux `GET /api/ui/services` ; évaluer le comparateur [#500](https://github.com/AlbanAndrieu/fastapi-sample/pull/500). Aucune fusion ni promotion d'un statut sans preuve horodatée.
2. **H17 :** tests unitaires de [#501](https://github.com/AlbanAndrieu/fastapi-sample/pull/501), L2/L3 sur checkout dédié, puis les quatre reçus `compose.json`, `sample.json`, `site.json`, `status.json` (hors Git public) ; mêmes révisions/refs, refus anonyme et révocation, `on_demand`, `sentry-edge`, rollback. [Runbook Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/runbooks/h17-catalog-runtime-acceptance.md).
3. **H13 :** confirmer CI/revue sur SHA précis ; traiter Trivy sans neutraliser les scanners, valider Cloudflare Service Auth pour ZAP Web/OpenAPI, puis CycloneDX → Dependency-Track → DefectDojo, findings/réimport et pilote SSH/TLS/PQC autorisé. `DENIED/NOT_RUN` ne sont pas `PASS`.
4. **H05 (recette complète) :** corréler `app.query`, Gatus, Prometheus, catalogue V2 et UI après veille/reconnexion avec mêmes points de vue et provenance ; classer `PROFILE_INACTIVE`, `scheduled`, `stale`, `denied` sans inventer des pannes.
5. **Quick wins sans reclassification :** relever l'état réel FreshRSS/cron en journée et le dimanche (H21), tester persistance post-reboot HAOS/Ollama (H19/H10), puis décider du pilote NetBox/IoT H18. Aucun changement de production automatique.

## Upgrade de la stack — livrables associés

- [FastAPI #502 fusionnée](https://github.com/AlbanAndrieu/fastapi-sample/pull/502) : builder Docker `uv 0.8.14 → 0.12.22`, synchronisé avec `mise.lock` et les workflows ; contrôle statique de cohérence **PASS**, tests dépôt/L2/L3 et image `NOT_RUN`. L'upgrade uv vers 0.13.13 nécessite une passe de lockfile/workflows validée séparément.
- [Compose #524 fusionnée](https://github.com/AlbanAndrieu/nabla-compose/pull/524) : gitlink de `apps/fastapi-sample` vers la release **1.56.1** (`d6b7849`, depuis `b176a94a`) et runbook de déploiement/rollback. Aucun nouveau déploiement TrueNAS n'est attesté par ce gitlink.
- **Résiduel H13** : le lock npm de 1.56.0 contient `node_modules/tar@8.0.5` mais aussi `npm@11.19.0` avec `npm/node_modules/tar@7.5.19` embarqué. [Issue #483](https://github.com/AlbanAndrieu/fastapi-sample/issues/483) à traiter via parent npm/`@semantic-release/npm`, lock régénéré, puis Trivy et CI ; ne pas effacer de scan.
- **Suite de l'upgrade Python** : `fastapi@0.162.5` dans `uv.lock`; la release `0.165.2` publiée le 05/12 attend la règle Renovate de 7 jours et un vrai `uv lock --upgrade-package fastapi` plus tests d'intégration. Aucune modification manuelle des hashes ou résolutions.

## Validation et décision

Le terminal GitHub/API ne prouve pas les gates Workstation : `just docs-links`, `uv run pytest -q tests/unit/test_engineering_roadmap_reconciliation.py tests/unit/test_site_health_v2.py`, L2/L3 et CI sur **SHA final** sont **NOT_RUN** dans cette revue. Sans LAN autorisé, conserver `DEPLOYED/ACCEPTED = NOT_RUN` pour les modifications des PR #500/#501.

**Décision reportée** : D (H10/H04, isolation et Deception Lab) précède C (H19/H18, HAOS et IoT) ; H17/H05/H13 sont prioritaires. Les quick wins H21 ne changent pas le rang de ces gates ; le guide local FastAPI peut exécuter un préflight H05 avant H17 sans inverser le portefeuille.
