# Tâches — Durcissement RoutePolicy et qualité CI — P2/Atlas L3

## 1. Résidus à réceptionner

- [x] 1.1a Couvrir hors ligne les refus JWT/ASGI/MCP/WebSocket/A2A : signature, issuer/audience, algorithme (`none`, HS256 avec clé publique, RS512), JWKS indisponible, identifiants non ASCII (500 corrigé en 401/403).
- [ ] 1.1 Recetter ces refus sur l'image déployée (Cloud puis TrueNAS), au SHA exact.
- [x] 1.2a Exécuter `tests/integration` sur Postgres 16 et Redis éphémères locaux : 18 PASSED, 0 SKIPPED (22/12/2026). La CI reste la référence Postgres 17.
- [ ] 1.2 Rendre mypy vert puis requis dans la gate ; joindre les reçus CI Postgres/Redis PASSED au SHA de la PR.
- [ ] 1.3 Valider la parité /api/public-topology avec contrat Compose sur une révision V2 identique.
- [ ] 1.4 Profiler avant tout refactoring ; joindre mesures réelles et maintenir rollback des changements.

## 2. Contrôle et clôture

- [ ] 2.1 Valider `openspec validate harden-routepolicy-ci-p2 --strict` avec le CLI épinglé.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
