# Tâches — Intégrations et pass-triage commun — F15/F17/F18/PT-01

## 1. Résidus à réceptionner

- [ ] 1.1 Comparer deux rapports pass-triage natif et commun au même SHA, y compris NOT_RUN et SKIPPED.
- [ ] 1.2 [CODE] Valider scopes GitHub App, clés MCP/Keycloak, refus de mauvaise audience et journaux sans secret.
- [ ] 1.3 Recetter Slack/Apprise, coûts en tokens, limites et erreurs de réseau sans relance incontrôlée.
- [x] 1.3a [CODE] Livrer sans attendre dans le CLI natif : base rafraîchie, repli REST, première tâche `[CODE]` sans PR ouverte, publication en Draft avec runtime NOT_RUN, [registre de décisions](../../../docs/agents/pass-decisions.md), aucun modèle Claude dans l'exemple LiteLLM.
- [ ] 1.3b OpenClaw : porter la sélection `[CODE]` dans le moteur commun et retirer Claude de `pass-gate.sh` ; preuve : une PR Draft `pass/*` ouverte par une passe planifiée.
- [ ] 1.4 Ne remplacer le CLI natif ou activer l'agent autonome qu'après réception indépendante.

## 2. Contrôle et clôture

- [ ] 2.1 Valider `openspec validate verify-integrations-agent-parity-p1 --strict` avec le CLI épinglé.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
