# FreshRSS → Langfuse / LiteLLM → FastAPI Cloud

**Runbook canonique (28/11/2026).** [Historique des erreurs CLI et de déploiement](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/runbooks/freshrss-ai-publication.md). Les réussites du code/CI ne valent pas preuve de flux en production.

## Chaîne et frontières

1. **TrueNAS exclusivement** : deux GET GReader approuvés depuis un compte FreshRSS **dédié aux flux publics** (le jeton GReader peut écrire, donc ne pas lui attribuer d'abonnements privés). Adapter Cloudflare Access avec une paire de credentials de service si nécessaire.
2. **Contrat IA** : projection de technologies depuis Backstage V2 versionné ; prompt Langfuse `nabla-homelab-rss-relevance` label `production`, version vérifiée ; modèle LiteLLM privé `fastapi-qwen`, clé virtuelle dédiée avec quota. Maximum cinq articles par passe, rotation parmi les 100 derniers ; pas de fallback vers un fournisseur externe.
3. **Publication** : mode CLI `--publish` explicitement approuvé, POST `/federation/rss` signé HMAC. Seuls SHA-256 opaque de l'identité de l'article et tags de technologies traversent Cloud, jamais titre, URL, contenu, raison du modèle ou secret.
4. **Cloud** : `RSS_RELEVANCE_PUBLICATION_ENABLED=true`, `REDIS_URL` commun entre workers et `TRUENAS_FEDERATION_SECRET` (≥32 caractères, identique TrueNAS) ; anti-rejeu et TTL 24 h. `GET /api/site/rss/v1` expose la projection publique validée ; Site Alban rejoint les ID aux flux publics sur allowlist et active son mode IA de façon explicite.

## Configuration minimale (ne pas afficher les valeurs)

- TrueNAS : `FRESHRSS_RELEVANCE_AUTH` (`securityagent/<jeton GReader>`, Vaultwarden `nabla/prod/fastapisample`), `FRESHRSS_GREADER_ROOT=http://172.17.0.24:30108/api/greader.php/reader/api/0/` (accès LAN direct, sans Cloudflare Access ; seules deux racines sont acceptées), `LANGFUSE_BASE_URL` + `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY`, `LITELLM_URL` + clé virtuelle, `TRUENAS_FEDERATION_CLOUD_URL=https://fastapi-sample.fastapicloud.dev` et secret HMAC.
- Cloud : activation publication, Redis et même secret HMAC ; le GET public doit renvoyer **404** tant que l'option est désactivée, **503** en l'absence de publication valide et **200** après ingestion.
- Ne pas affecter le budget LiteLLM, l'autorisation OWNER ni les accès LAN pour masquer un rejet. Ne pas activer cron avant vérification de quota et pertinence.

## Validation graduée sur une image TrueNAS identifiée

```bash
sudo docker exec fastapi-sample /code/.venv/bin/python -m nabla.integrations.rss_relevance_live --help

# Aucun appel réseau, booléens seulement ; exit 2 si config incomplète
sudo docker exec fastapi-sample /code/.venv/bin/python -m nabla.integrations.rss_relevance_live --preflight

# GET GReader approuvés ; ne divulgue que articles_received (<= 5)
sudo docker exec -e FRESHRSS_RELEVANCE_RUN_APPROVED=YES fastapi-sample \
  /code/.venv/bin/python -m nabla.integrations.rss_relevance_live --probe-freshrss

# Classification réelle, ne publie rien ; attention à ne pas relayer les titres
sudo docker exec -e FRESHRSS_RELEVANCE_RUN_APPROVED=YES fastapi-sample \
  /code/.venv/bin/python -m nabla.integrations.rss_relevance_live --once

# Seulement après acceptation de la classification et du coût IA
sudo docker exec -e FRESHRSS_RELEVANCE_RUN_APPROVED=YES \
  -e FRESHRSS_RELEVANCE_PUBLISH_APPROVED=YES fastapi-sample \
  /code/.venv/bin/python -m nabla.integrations.rss_relevance_live --publish

curl -i --max-time 10 https://fastapi-sample.fastapicloud.dev/api/site/rss/v1
```

`--check` est uniquement un contrat hors réseau ; `--preflight` est local hors réseau ; `--probe-freshrss` **seul** prouve la lecture effective des articles par TrueNAS ; `--once` teste le modèle ; `--publish` teste le POST Cloud. Ne jamais confondre ces preuves. Si la commande n'est pas reconnue, redéployer l'image contenant [#464](https://github.com/AlbanAndrieu/fastapi-sample/pull/464). Si `REJECTED`, relever seulement la catégorie d'erreur expurgée et le marqueur de phase (catalogue, Langfuse, GReader, LiteLLM, fédération).

## Conditions de fin

Une publication `state=published` avec `count>0`, suivie d'un GET Cloud HTTP 200 avec `items.length>0` et la révision de catalogue attendue ; contrôle des coûts par passe et absence de fuite de données. Le test `state=no_relevant_articles` est normal, mais **ne prouve pas** que le contenu a été publié.

Tests offline : `python -m pytest -q tests/unit/test_rss_relevance_live.py tests/unit/test_rss_publication.py` (si ces modules sont présents), sans appels réseau réels.
