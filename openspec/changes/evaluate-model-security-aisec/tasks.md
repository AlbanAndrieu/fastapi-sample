# Tâches — Évaluations de modèles et guardrails — AISEC-01/02/03

## 1. Résidus à réceptionner

- [x] 1.1 [CODE] Préparer matrice Promptfoo à six scénarios juridiques fictifs, deux paires de modèles et baseline fixée. **CODED/TESTED hors ligne (23/12)** : six cas `evals/use-cases-v1.json` (`legal`), paires `LOCAL_PAIRS` bonsai/qwen avec base = baseline à température 0 (`promptfooconfig.yaml`) ; test négatif cellule manquante/doublon/tronquée → jamais PASS (`tests/test_model_comparison_pairs.py`). Runs NOT_RUN (1.2, OWNER).
- [ ] 1.2 [OWNER] Exécuter runs locaux autorisés, puis appels cloud uniquement après décision OWNER et préflight des clés/budgets (décision du 23/12/2026 : budget existant du groupe LiteLLM `coder`, 30 USD / 7 j ; données synthétiques).
- [ ] 1.3 Comparer MCP direct et via LiteLLM, juges LLM, limites 429 et règles de skill/support hors périmètre.
- [ ] 1.4 Recueillir latence, tokens, coûts, score/jugement et traces Langfuse expurgées ; valider avec le runbook AISEC.

## 2. Contrôle et clôture

- [x] 2.1 Valider `openspec validate evaluate-model-security-aisec --strict` avec le CLI épinglé. Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
