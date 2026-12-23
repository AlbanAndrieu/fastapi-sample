# Tâches — AI Security Lab V3

## 1. Mise en œuvre et réception

- [x] 1.1 Coder le canari, sa révocation, la détection fragmentée et les limites hors ligne ; cas supplémentaires de délai coopératif, fragmentation vide, UTF-8, identité et exceptions, sans nouvelle route.
- [ ] 1.2 Valider sous Python 3.13 dans le checkout complet (L1/L2/L3) ; OpenSpec 2.4.1 strict validé lors de la réconciliation. Le seul contrôle local du module ne remplace pas L1/L2/L3.
- [ ] 1.3 [CODE] Adapter le serveur MCP existant : authentification réelle, scope synthétique, isolation par session, timeout réseau **dur**, limite de taille et garde avant SSE ; prouver les refus de données réelles.
- [x] 1.4a [AISEC-01/02/03] Étendre **le runner existant** avec `--offline-mcp`, deux chemins simulés, trois cas déterministes et reçus JSON expurgés ; aucune ACL ni passerelle réelle validée.
- [x] 1.4 [CODE] [AISEC-01/02/03] Réutiliser le tool `check_model_security`, le runner `scripts/run-model-comparison.py` et Promptfoo existants ; ajouter matrice de comparaison MCP direct/relai (même appel synthétique) et tests support hors scope, marqueur et contrôle positif déterministes. Ne pas dupliquer le runner. **CODED/TESTED hors ligne (23/12)** : `--offline-mcp` exécute le vrai `_run_case` de `check_model_security` sur transport httpx figé, même appel sur les deux libellés de route ; contrôle positif, hors scope et marqueur (jamais renvoyé) ; tests négatifs fuite/mauvais appel. Routes réelles, ACL et LiteLLM NOT_RUN (1.5).
- [ ] 1.5 [AISEC-01] Recetter les refus d'ACL, quotas 429, streaming borné, séparation des identités et reçu expurgé ; aucun accès public ni réel.
- [ ] 1.6 [AISEC-02/03] Rejouer les comparaisons Bonsai/Qwen base versus variantes sur six cas juridiques synthétiques existants et la suite scope support ; modèles GPT-4.1/mini coût marginal réputé nul, autres plafonds et consentement cloud conservés, juge et revue humaine complémentaires ; couverture, tokens, latence, provenance et erreurs/NOT_RUN.

La roadmap conserve priorité, état et preuve ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
