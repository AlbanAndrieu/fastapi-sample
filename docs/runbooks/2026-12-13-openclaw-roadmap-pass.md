# Passe roadmap OpenClaw — 2026-12-13

| item | classe | blocage | question ou commande de réception |
| --- | --- | --- | --- |
| H17 · F11 — FastAPI / Compose / Site Alban | RUNTIME | Part FastAPI déjà couverte hors ligne : garde de révision fail closed (`nabla/api/site_health_v2.py:179`, test `tests/unit/test_site_health_v2.py:254`, #501). Reste le rapprochement inter-dépôts `entityRef` / `catalogRevision` / ressource hôte avec le catalogue Compose et les cartes Site Alban, et l'audit des consommateurs avant retrait legacy : réception `NOT_RUN` (aucun accès Compose/Site dans cette passe). | Comparer `catalogRevision` de `GET /api/ui/services` (FastAPI) avec `entities.json` de nabla-compose et avec les cartes nabla-site-alban ; propriétaire/mainteneur Compose + Site. |
| F01/F06 — FastAPI | RUNTIME | Part code fusionnée via #481 (tests unitaires `pending`/`stale`/`scheduled` verts, 46 tests de la porte). Reste la recette navigateur mobile et production : réception `NOT_RUN` (pas de navigateur ni d'accès OWNER dans cette passe). | Suivre `docs/runbooks/home-operations-transition.md` § « Recette navigateur — public » (points 1 à 6) sur Cloud puis TrueNAS ; propriétaire. |
