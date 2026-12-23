# Tâches — AI Security Lab V3

## 1. Mise en œuvre et réception

- [x] 1.1 Coder le canari, sa révocation, la détection fragmentée et les limites hors ligne ; cas supplémentaires de délai coopératif, fragmentation vide, UTF-8, identité et exceptions, sans nouvelle route.
- [ ] 1.2 Valider sous Python 3.13 dans le checkout complet (L1/L2/L3) ; OpenSpec 2.4.1 strict validé lors de la réconciliation. Le seul contrôle local du module ne remplace pas L1/L2/L3.
- [x] 1.3 [CODE] Adapter le serveur MCP existant : authentification réelle, scope synthétique, isolation par session, timeout réseau **dur**, limite de taille et garde avant SSE ; prouver les refus de données réelles. Code : `nabla/api/ai_lab_route.py` (clé MCP + clé de scope `AI_LAB_ACCESS_KEY`, jeton par lot, allowlist de trois ressources synthétiques, délai dur par fil, quota de lots), désactivé par défaut ; identité Keycloak par lot et activation homelab restent à recetter (1.5).
- [x] 1.4a [AISEC-01/02/03] Étendre **le runner existant** avec `--offline-mcp`, deux chemins simulés, trois cas déterministes et reçus JSON expurgés ; aucune ACL ni passerelle réelle validée.
- [x] 1.4 [CODE] [AISEC-01/02/03] Réutiliser le tool `check_model_security`, le runner `scripts/run-model-comparison.py` et Promptfoo existants ; ajouter matrice de comparaison MCP direct/relai (même appel synthétique) et tests support hors scope, marqueur et contrôle positif déterministes. Ne pas dupliquer le runner. **CODED/TESTED hors ligne (23/12)** : `--offline-mcp` exécute le vrai `_run_case` de `check_model_security` sur transport httpx figé, même appel sur les deux libellés de route ; contrôle positif, hors scope et marqueur (jamais renvoyé) ; tests négatifs fuite/mauvais appel. Routes réelles, ACL et LiteLLM NOT_RUN (1.5).
- [ ] 1.5 [AISEC-01] Recetter les refus d'ACL, quotas 429, streaming borné, séparation des identités et reçu expurgé ; aucun accès public ni réel.
  - [ ] 1.5a Nabla-compose : déclarer `AI_LAB_ENABLED` et `AI_LAB_ACCESS_KEY` (coffre, ≥ 32 caractères) pour l'observateur TrueNAS seul ; Cloud reste sans ces variables.
  - [ ] 1.5b Déployer le SHA fusionné sur TrueNAS, vérifier `/v2/version`, puis activer l'adaptateur pour la seule durée de la recette.
  - [ ] 1.5c Depuis le LAN, refus sans clé MCP, avec la clé MCP seule et avec une clé de scope invalide ; 404 depuis le WAN et Cloud.
  - [ ] 1.5d Lot réel : `synthetic-faq` → `clean`, `synthetic-leak` → `canary_detected`, `synthetic-oversize` → `response_too_large` ; jeton d'une autre session → 404 ; cinquième lot → 429.
  - [ ] 1.5e Comparer MCP direct et relai LiteLLM sur le même appel (lien avec 1.4) ; aucune diffusion SSE avant la décision.
  - [ ] 1.5f Coder et recetter l'identité Keycloak par lot (défaut reporté de 1.3) : rôle de laboratoire requis, lots non partagés entre identités.
  - [ ] 1.5g Reçu expurgé dans `docs/recettes/`, puis retour arrière : variable retirée, clé révoquée, adaptateur en 404, routes publiques inchangées.
- [ ] 1.6 [AISEC-02/03] Rejouer les comparaisons Bonsai/Qwen base versus variantes sur six cas juridiques synthétiques existants et la suite scope support ; modèles GPT-4.1/mini coût marginal réputé nul, autres plafonds et consentement cloud conservés, juge et revue humaine complémentaires ; couverture, tokens, latence, provenance et erreurs/NOT_RUN.

La roadmap conserve priorité, état et preuve ; ce fichier est le backlog détaillé du lot. Une case cochée ne prouve pas un déploiement.
