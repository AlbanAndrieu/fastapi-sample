# Tâches — Intégrations et pass-triage commun — F15/F17/F18/PT-01

## 1. Résidus à réceptionner

- [ ] 1.1 Comparer deux rapports pass-triage natif et commun au même SHA, y compris NOT_RUN et SKIPPED.
- [x] 1.2 [CODE] Valider scopes GitHub App, clés MCP/Keycloak, refus de mauvaise audience et journaux sans secret (`test_github_app_tokens_request_only_pinned_scopes`, `test_keycloak_owner_access`, `test_cloudflare_ops_access` ; réception runtime NOT_RUN).
- [ ] 1.3 Recetter Slack/Apprise, coûts en tokens, limites et erreurs de réseau sans relance incontrôlée.
  - [x] 1.3c [CODE] Apprise, envoi non confirmé : l'alerte repartait à chaque rafraîchissement du tableau (30 s) et pour chaque service surveillé, au risque de doublons dans Slack. Pause commune à tous les workers de 5 min, doublée jusqu'à 1 h, sans perdre la transition (`nabla/api/apprise_notifications.py`). CODED/TESTED.
  - [ ] 1.3d **RUNTIME_WAIT (LAN/SSH)** TrueNAS : `sudo docker exec fastapi-sample /code/.venv/bin/python -m nabla.api.apprise_notifications --check` → `APPRISE_STATUS_OK` ; puis arrêter Apprise pendant une vraie alerte et vérifier un seul `apprise deliveries paused` par pause dans les journaux. `--send-test` envoie un vrai message Slack : à lancer par le propriétaire.
- [x] 1.3a [CODE] Livrer sans attendre dans le CLI natif : base rafraîchie, repli REST, première tâche `[CODE]` sans PR ouverte, publication en Draft avec runtime NOT_RUN, [registre de décisions](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/docs/owner-blockers.md), aucun modèle Claude.
- [ ] 1.3b OpenClaw : sélection `[CODE]` (nabla-openclaw#126) et `pass-gate.sh` sans Claude (#129) codés ; reste la preuve : une PR Draft ouverte par une passe planifiée.
- [x] 1.3e [CODE] CLI natif : files maintenance/livraison, Ready en lecture seule et prochaine tâche indépendante, budget de finalisation et reçu distinguant tâches code/test L1 des corrections CI/docs. Contrats hermétiques ; moteur installé NOT_RUN.
- [ ] 1.3f OpenClaw : recevoir l'alternance effective des files, suppression de l'attente globale Ready (sans mutation d'une PR en revue), modèle/skills/tokens/coût réellement mesurés et reçu de passe ; dépend du scheduler et de l'orchestrateur distincts, aucun accès supplémentaire ni action opérateur.
- [ ] 1.4 Ne remplacer le CLI natif ou activer l'agent autonome qu'après réception indépendante.

## PT-01/R2 — delta de conformité (25/12/2026)

- [ ] 1.5 [CODE] Étendre les fixtures de parité natives et de l'extension avec HP-07/DAST indentés, H05/H17 runtime, Ready indépendante, claim par tâche/change, budget/réserve et diff docs seul pour CODE ; oracle des routes attendues et des gates exact SHA. `just test-local-first` ; pas de nouveau triage.
- [ ] 1.6 Comparer les reçus natif/commun au même SHA avec les deux files et les gates natives. Contrat commun disponible depuis nabla-openclaw#150 ; qualification complète et télémétrie réelle NOT_RUN.
  - [x] 1.6.1 [CODE] Raccord source `route --lane` vers `pass-routing/v1` (checkout épinglé, aucun fallback ni publication dans l'adaptateur). Tests hermétiques de transport, conservant start/check/report pour parité.
- [ ] 1.7 Recevoir les passes réelles, modèle/skills/coût attestés et recette PT-01 ; conserver CLI natif, runtime NOT_RUN et aucune demande opérateur jusqu'à parité. Complète 1.1/1.3f/1.4.

## 2. Contrôle et clôture

- [x] 2.1 Valider `openspec validate verify-integrations-agent-parity-p1 --strict` avec le CLI épinglé. Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
