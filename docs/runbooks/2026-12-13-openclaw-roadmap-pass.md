# Passe roadmap OpenClaw — 2026-12-13

| item | classe | blocage | question ou commande de réception |
| --- | --- | --- | --- |
| H17 · F11 — FastAPI / Compose / Site Alban | RUNTIME | Part FastAPI déjà couverte hors ligne : garde de révision fail closed (`nabla/api/site_health_v2.py:179`, test `tests/unit/test_site_health_v2.py:254`, #501). Reste le rapprochement inter-dépôts `entityRef` / `catalogRevision` / ressource hôte avec le catalogue Compose et les cartes Site Alban, et l'audit des consommateurs avant retrait legacy : réception `NOT_RUN` (aucun accès Compose/Site dans cette passe). | Comparer `catalogRevision` de `GET /api/ui/services` (FastAPI) avec `entities.json` de nabla-compose et avec les cartes nabla-site-alban ; propriétaire/mainteneur Compose + Site. |
