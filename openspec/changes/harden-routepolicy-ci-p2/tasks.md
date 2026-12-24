# Tâches — Durcissement RoutePolicy et qualité CI — P2/Atlas L3

## 1. Résidus à réceptionner

- [x] 1.1a Couvrir hors ligne les refus JWT/ASGI/MCP/WebSocket/A2A : signature, issuer/audience, algorithme (`none`, HS256 avec clé publique, RS512), JWKS indisponible, identifiants non ASCII (500 corrigé en 401/403).
- [ ] 1.1 Recetter ces refus sur l'image déployée (Cloud puis TrueNAS), au SHA exact.
  - [x] 1.1b Cloud 1.93.0 (`deployment_id` `a207f7c0-fcaa-4cbc-93d9-0eec75cd8cc1`), 23/12/2026 23:22 UTC : `scripts/check-deployed-refusals.py` → PASS, 43/43 refus rendus par FastAPI (34 × 401, 9 × 503 « clé absente ») : anonyme, JWT `none`/HS256/RS256 inconnu, identifiants non ASCII (plus de 500), routes Strix vuln-0001. Limite : les signatures Cloudflare Access et la clé MCP ne sont pas configurées sur Cloud (503), donc non exercées.
  - [x] 1.1d Rejoué après #651 sur Cloud 1.94.2 (`deployment_id` `9b77064c-c00b-4d65-bf26-cc1e6b57747f`), 24/12/2026 10:11 UTC : PASS, 43/43, mêmes codes. Encore 43/43 sur 1.95.0 à 11:05 UTC.
  - [ ] 1.1c **RUNTIME_WAIT (accès SSH/LAN TrueNAS indisponible le 23/12)** TrueNAS : depuis un poste du LAN, `python3 scripts/check-deployed-refusals.py --base-url http://172.17.0.24:8091`. Attendu : code 0, `verdict: PASS`, `build_revision` égal au SHA de `master` ; `/mcp`, configuré sur TrueNAS, doit y répondre 401 et non 503. Joindre le reçu JSON (codes HTTP seuls).
- [x] 1.2a Exécuter `tests/integration` sur Postgres 16 et Redis éphémères locaux : 18 PASSED, 0 SKIPPED (22/12/2026). La CI reste la référence Postgres 17.
- [x] 1.2b Rendre `mypy nabla` vert (293 erreurs → 0) et l'exécuter dans la gate locale et la CI Python ; les vrais défauts trouvés sont couverts par `tests/unit/test_sdk_contracts.py`.
- [x] 1.2 Joindre les reçus CI mypy et Postgres/Redis PASSED (intégrations sautées en Draft) : sur `master` `3e1139dd`, 23/12/2026, jobs relancés après fusion : `mypy nabla` sans erreur sur 254 fichiers, PostgreSQL 13 PASSED (job 159018591076), Redis 5 PASSED (job 159018591229).
- [x] 1.2c Relever dans `pyproject.toml` les planchers `mcp>=2` et `unleashclient>=7` exigés par le code, avec `uv.lock` (versions résolues inchangées) ; réglage `UNLEASH_REQUEST_RETRIES` retiré, sans effet depuis le SDK 7 (3 tentatives fixes).
- [ ] 1.2d Recetter sur l'image déployée un appel MCP sortant (HTTP et stdio) et la lecture d'un flag Unleash.
- [x] 1.2e `/test/users/{id}` (développement seul) : UUID accepté, lecture limitée au compte de l'appelant ; compte d'autrui et identifiant inconnu donnent le même 404 (`tests/unit/test_users_own_account.py`).
- [x] 1.3 Valider la parité /api/public-topology avec contrat Compose sur une révision V2 identique : le 23/12/2026, projection du code contre nabla-compose `7fe0fef`, 191 nœuds et 395 relations identiques, même `catalogRevision` (`sha256:bf24bf9e2e13…`) que Cloud 1.93.0. Adresses LAN des descriptions masquées (`[LAN]`) ; test permanent sur l'instantané embarqué.
  - [ ] 1.3b Lire la réponse servie de `/api/public-topology` avec la clé diagnostics (Cloud puis TrueNAS) et comparer les mêmes comptes ; NOT_RUN sans clé.
- [ ] 1.4 Profiler avant tout refactoring ; joindre mesures réelles et maintenir rollback des changements.
  - [x] 1.4a Profil hors ligne (ASGI en processus, 60 appels, médiane CPU, 24/12/2026) : `/ping` 0,6 ms, `/` 1,7 ms, `/api` 0,9 ms, `/openapi.json` 0,8 ms, `/api/ui/services` 2,8 ms avec catalogue en cache. Cloud 1.95.0, 5 appels par route, médiane de premier octet : 134 à 160 ms, réseau dominant. Aucun refactoring général justifié.
  - [x] 1.4b [CODE] Seul point chaud : catalogue GitHub injoignable, `/api/ui/services` anonyme revalidait tout l'instantané à chaque appel (7,9 ms CPU sur la boucle). Projection gardée en mémoire (`load_projected_snapshot`) : 2,87 ms. CODED/TESTED ; rollback par revert.
  - [ ] 1.4c **RUNTIME_WAIT (LAN/SSH)** Mêmes routes sur TrueNAS sous charge réelle, avec CPU et RAM du conteneur.

## 2. Contrôle et clôture

- [x] 2.1 Valider `openspec validate harden-routepolicy-ci-p2 --strict` avec le CLI épinglé. Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
