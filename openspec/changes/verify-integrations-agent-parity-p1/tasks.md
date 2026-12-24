# Tâches — Intégrations et pass-triage commun — F15/F17/F18/PT-01

## 1. Résidus à réceptionner

- [ ] 1.1 Comparer deux rapports pass-triage natif et commun au même SHA, y compris NOT_RUN et SKIPPED.
- [x] 1.2 [CODE] Valider scopes GitHub App, clés MCP/Keycloak, refus de mauvaise audience et journaux sans secret (`test_github_app_tokens_request_only_pinned_scopes`, `test_keycloak_owner_access`, `test_cloudflare_ops_access` ; réception runtime NOT_RUN).
- [ ] 1.3 Recetter Slack/Apprise, coûts en tokens, limites et erreurs de réseau sans relance incontrôlée.
- [x] 1.3a [CODE] Livrer sans attendre dans le CLI natif : base rafraîchie, repli REST, première tâche `[CODE]` sans PR ouverte, publication en Draft avec runtime NOT_RUN, [registre de décisions](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/docs/owner-blockers.md), aucun modèle Claude.
- [ ] 1.3b OpenClaw : sélection `[CODE]` (nabla-openclaw#126) et `pass-gate.sh` sans Claude (#129) codés ; reste la preuve : une PR Draft ouverte par une passe planifiée.
- [ ] 1.4 Ne remplacer le CLI natif ou activer l'agent autonome qu'après réception indépendante.

## 2. Contrôle et clôture

- [x] 2.1 Valider `openspec validate verify-integrations-agent-parity-p1 --strict` avec le CLI épinglé. Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
