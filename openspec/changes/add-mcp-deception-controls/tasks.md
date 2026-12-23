# Tâches — AI Security Lab V3

## 1. Mise en œuvre et réception

- [x] 1.1 Coder le canari, sa révocation, la détection fragmentée et les limites hors ligne ; cas supplémentaires de délai coopératif, fragmentation vide, UTF-8, identité et exceptions, sans nouvelle route.
- [ ] 1.2 Valider sous Python 3.13 dans le checkout complet (L1/L2/L3) ; OpenSpec 2.4.1 strict validé lors de la réconciliation. Le seul contrôle local du module ne remplace pas L1/L2/L3.
- [x] 1.3 [CODE] Adapter le serveur MCP existant : authentification réelle, scope synthétique, isolation par session, timeout réseau **dur**, limite de taille et garde avant SSE ; prouver les refus de données réelles. Code : `nabla/api/ai_lab_route.py` (clé MCP + clé de scope `AI_LAB_ACCESS_KEY`, jeton par lot, allowlist de trois ressources synthétiques, délai dur par fil, quota de lots), désactivé par défaut ; identité Keycloak par lot et activation homelab restent à recetter (1.5).
- [x] 1.4a [AISEC-01/02/03] Étendre **le runner existant** avec `--offline-mcp`, deux chemins simulés, trois cas déterministes et reçus JSON expurgés ; aucune ACL ni passerelle réelle validée.
- [ ] 1.4 [CODE] [AISEC-01/02/03] Réutiliser le tool `check_model_security`, le runner `scripts/run-model-comparison.py` et Promptfoo existants ; ajouter matrice de comparaison MCP direct/relai (même appel synthétique) et tests support hors scope, marqueur et contrôle positif déterministes. Ne pas dupliquer le runner.
- [ ] 1.5 [AISEC-01] Recetter les refus d'ACL, quotas 429, streaming borné, séparation des identités et reçu expurgé ; aucun accès public ni réel.
- [ ] 1.6 [AISEC-02/03] Rejouer les comparaisons Bonsai/Qwen base versus variantes sur six cas juridiques synthétiques existants et la suite scope support ; modèles GPT-4.1/mini coût marginal réputé nul, autres plafonds et consentement cloud conservés, juge et revue humaine complémentaires ; couverture, tokens, latence, provenance et erreurs/NOT_RUN.

La roadmap conserve priorité, état et preuve ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
