# Tâches — Durcissement RoutePolicy et qualité CI — P2/Atlas L3

## 1. Résidus à réceptionner

- [ ] 1.1 Ajouter puis recetter tests négatifs JWT/ASGI/MCP/WebSocket/A2A : signatures, issuer/audience, JWKS et refus.
- [ ] 1.2 Exécuter mypy et tests/integration sur Postgres/Redis éphémères avec reçu PASSED et non SKIPPED.
- [ ] 1.3 Valider la parité /api/public-topology avec contrat Compose sur une révision V2 identique.
- [ ] 1.4 Profiler avant tout refactoring ; joindre mesures réelles et maintenir rollback des changements.

## 2. Contrôle et clôture

- [ ] 2.1 Valider `openspec validate harden-routepolicy-ci-p2 --strict` avec le CLI épinglé.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
