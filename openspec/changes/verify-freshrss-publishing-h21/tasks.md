# Tâches — Chaîne FreshRSS → Langfuse → LiteLLM → FastAPI — H21/F16

## 1. Résidus à réceptionner

- [ ] 1.1 Vérifier préflight FreshRSS/GReader/Backstage, prompt Langfuse production et budget LiteLLM.
- [ ] 1.2 Jouer classification hors publication puis publication opt-in et GET Cloud state=published avec articles récents.
- [ ] 1.3 Valider HMAC, TTL, unicité du cron, couverture dimanche, refus d'accès et déduplication.
- [x] 1.4 [OWNER] Recueillir la décision OWNER avant activation du consommateur Site Alban (activation décidée le 23/12/2026 ; variables Vercel et réception NOT_RUN).

## 2. Contrôle et clôture

- [ ] 2.1 Valider `openspec validate verify-freshrss-publishing-h21 --strict` avec le CLI épinglé.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
