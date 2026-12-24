# Tâches — Chaîne FreshRSS → Langfuse → LiteLLM → FastAPI — H21/F16

## 1. Résidus à réceptionner

- [ ] 1.1 Vérifier préflight FreshRSS/GReader/Backstage, prompt Langfuse production et budget LiteLLM.
- [ ] 1.2 Jouer classification hors publication puis publication opt-in et GET Cloud state=published avec articles récents.
  - [x] 1.2a Publication reçue sur Cloud 1.93.0 le 24/12/2026 : GET `/api/site/rss/v1` HTTP 200, 2 articles à 02:20 UTC puis 4 à 03:20 UTC (les 2 premiers conservés, aucun doublon) ; champs publics limités à `article_id` et `matched`, `catalogRevision` identique au catalogue servi.
  - [ ] 1.2b **RUNTIME_WAIT (LAN/SSH)** Côté TrueNAS : `sudo docker exec fastapi-sample /code/.venv/bin/python -m nabla.integrations.rss_relevance_live --preflight` (booléens seulement), puis la trace Langfuse d'une passe pour la pertinence et le coût.
- [ ] 1.3 Valider HMAC, TTL, unicité du cron, couverture dimanche, refus d'accès et déduplication.
  - [x] 1.3a Refus d'accès sur Cloud le 24/12/2026 : `/federation/rss` GET 405, POST sans signature 401, POST avec signature invalide 401.
  - [x] 1.3b [CODE] Déduplication, anti-rejeu, TTL de 24 h, borne de 150 articles et changement de révision ou de prompt : script Lua exécuté sur un vrai Redis (`tests/integration/test_publication_scripts_redis.py`), job CI « Redis integration ». Deux producteurs simultanés : même seconde → 409, sinon fusion par identifiant sans doublon.
  - [ ] 1.3c **nabla-compose** Couverture du dimanche absente : `fastapi-rss-publish` tourne `17 1-6 * * 1-6`, le TTL est de 24 h ; le flux expire donc au plus tard dimanche vers 06:17 et reste en 503 jusqu'à lundi 01:17 (heure de TrueNAS). FreshRSS tourne désormais 24/7 : la restriction n'a plus de motif connu. Défaut proposé, réversible : `dow` `0-6` dans `scripts/truenas/reconcile-cron-jobs.py`, sans allonger le TTL ici. Preuve : GET Cloud 200 un dimanche après 07:00.
  - [ ] 1.3d **RUNTIME_WAIT (LAN/SSH)** Unicité du cron réellement installé : `sudo midclt call cronjob.query '[["command","~","rss_relevance_live"]]' | jq 'length'` → 1.
- [x] 1.4 [OWNER] Recueillir la décision OWNER avant activation du consommateur Site Alban (activation décidée le 23/12/2026 ; variables Vercel et réception NOT_RUN).

## 2. Contrôle et clôture

- [x] 2.1 Valider `openspec validate verify-freshrss-publishing-h21 --strict` avec le CLI épinglé. Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
