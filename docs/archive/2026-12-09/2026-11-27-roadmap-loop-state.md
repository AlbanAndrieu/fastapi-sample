# État de la boucle roadmap — 27/11/2026

Skill `nabla-roadmap-loop`, session fastapi-sample, PR [#460](https://github.com/AlbanAndrieu/fastapi-sample/pull/460) (fusionnée), puis [#461](https://github.com/AlbanAndrieu/fastapi-sample/pull/461) (fusionnée, 1.44.2), puis la branche `refactor/agent-dead-code-20261128`. Détail des items : [roadmap, section du 27/11](../../engineering-roadmap.md#2026-11-27--implémentation-de-la-roadmap--retrait-de-federationtruenas-et-tests-js).

## Périmètre

- **fastapi-sample** : écrit par cette session (seul autre écrivain : la passe OpenClaw horaire à HH:12 sur la même branche ; `git fetch` et fusion avant chaque push).
- **nabla-compose**, **nabla-site-alban** : non écrits ici. Plusieurs sessions y travaillent déjà dans les mêmes checkouts (Nexus #454, Coder #453, ntopng, site-alban #340) et les worktrees sont exclus par la règle locale.

## Compteur

| Passe | Fin | Résultat |
| --- | --- | --- |
| 1 | 27/11 ~21:50 UTC | Recette lecture seule TrueNAS et Cloud (1.44.1), faux `fail` TrueNAS corrigé, `/federation/truenas` retiré, tests JS orphelins réalignés |
| 2 | 27/11 ~23:40 UTC | #460 fusionnée (`b3d6b510`) ; smoke direct : clé Cloud et Redis Cloud acceptés, `checks.freebox` perdu par `/healthz` corrigé (`fix/healthz-freebox-check-20261128`) ; TrueNAS pas encore à jour |
| 3 | 28/11 ~00:00 UTC | Sample TrueNAS coupé 1 à 17 min toutes les ~3 h par le recyclage `--max-requests` sous pression IO (Kafka) : retiré du `Dockerfile` ; réconciliation (roadmap F08, skill `local-first-quality` : L3 en clone partagé) ; correctifs dans #461 |

| 4 | 28/11 ~01:30 UTC | Premier chargement Cloud servi depuis Redis ; master-red transmet la clé de smoke (décision owner) ; skills injectables dans l'agent `/run` ; secret du relais généré sur TrueNAS ; mise à jour de Sample TrueNAS en échec (mémoire), relance à 07:20 Paris |
| 5 | 28/11 ~10:45 Paris | Code mort agent/MCP retiré ; SearXNG évalué (fournisseur possible côté TrueNAS seulement) ; relais TrueNAS → Cloud configuré des deux côtés, premier envoi attendu à 12:00 |

Réconciliation faite à la passe 3 ; prochaine à la passe 6. Les passes 2 à 5 ne valent que si un blocage tombe (fusion de #460, identifiant owner) : sinon elles se limitent à re-tester les blocages ci-dessous.

## Questions parquées (owner)

1. Fusionner la PR de `refactor/agent-dead-code-20261128` (code mort agent/MCP, roadmap) ; #461 fusionnée le 28/11 à 09:34 UTC (release 1.44.2), #460 le 27/11 à 23:04 UTC.
2. Relais de services : configuré des deux côtés le 28/11 (Sample TrueNAS en `b3d6b510` après la relance de 07:20, drapeaux et secret lus dans le conteneur ; Cloud `92afbf21` répond `401 signature_required`). Premier envoi reçu à 12:00:38 Paris (`result=sent`) ; Cloud affiche 79 `ok` au lieu de 10 : **ACCEPTED**, plus de question owner.
3. Smoke authentifié : master-red transmet la seule clé (décision owner du 28/11, dans #461). Reste à restreindre l'environnement `production-smoke` à `master`.
4. Compose : Apps TrueNAS arrêtées et comptées `fail` (3proxy, ConvertX, Stirling PDF, Zabbix, pgAdmin, Bitcoin Core) : les démarrer, ou les étiqueter `albandrieu.com/operational-state: disabled` si l'arrêt est voulu.
5. Compose : convergence Access des applications `fastapi-sample` et `fastapi-sample-api` avant `HOMELAB_OWNER_ACCESS_SSO=true`.
6. Compose : PSI IO de l'hôte à 50–78 % le 27/11 vers 23:30 UTC, latence de lecture `cpool` jusqu'à 0,9 s ; l'App `kafka` lit ~7 Mo/s en continu (chaîne Sentry, runbook : ne pas la réinitialiser). À expliquer côté Compose (rétention, consommateur en boucle ?).
7. Compose : tracearr, paperless-ngx et domain-watchdog passent `--requirepass` en ligne de commande, lisible par `docker inspect` ; ces trois mots de passe Redis ont été affichés dans la session du 28/11 : rotation par l'owner, et mot de passe par fichier ou variable.
8. Agent `POST /run` appelable anonymement sur Cloud (422 sur un corps invalide) : le restreindre à l'owner ou à une clé.
9. FreshRSS : créer le compte GReader dédié (flux publics seulement) et poser `FRESHRSS_RELEVANCE_AUTH` dans `.env.secrets` de Sample TrueNAS ; sans elle, l'outil MCP `triage_homelab_rss` et le classifieur de #462 répondent 503. `SEARXNG_URL` est déjà posé (28/11, actif à la prochaine mise à jour de Sample).

## À re-tester à la passe suivante

- Après déploiement de #460 : la ligne `TrueNAS` de `/api/ui/services` sur TrueNAS n'est plus `fail` (TrueNAS servait encore `02aab185` le 27/11 vers 23:30 UTC, conteneur démarré le 26/11).
- Après déploiement de #461 : plus de `Worker exiting` hors redémarrage du conteneur, RSS stable sur 24 h.
- Cloud : ligne `Plumber API` en `fail` (sonde légère) alors que TrueNAS la voit `warn`.
- F13 : Bitcoin Core `fail` hors fenêtre nocturne au lieu de `scheduled` (étiquette `operational-schedule: night` encore présente ?).
