# Passe FastAPI du 21/12/2026 — PR #603

## Pourquoi et preuve

Le triage impose `PR_CHECK_ROUGE #603` avant les nouveaux items H17/H13 : le préflight du run 50694675795 échoue au SHA 96b8746f3ed50909a9979ff6bdf7c544df9c6660. Les étapes GitHub identifient le préflight ; son journal détaillé est inaccessible derrière le proxy (stockage des journaux hors périmètre autorisé).

Reproduction locale indépendante : `uv run ruff check scripts/security/strix_report.py tests/unit/test_strix_report.py` échoue C901, complexité 13 > 10 ; `uv run ruff format --check` refuse le formatage. Après extraction du comptage et formatage : Ruff PASS, 13 tests Strix PASS (7 avant extension). Aucun seuil ni contrôle modifié. Cette preuve corrige les défauts reproduits sans prétendre identifier tous les messages du journal distant.

Consolidation H13 : ligne active mise à jour, acquis auth/500 et Tavily conservés sans réimplémentation ; tâches détaillées toujours dans OpenSpec. Priorité suivante inchangée : réception H17, puis dépendances H13. La séparation du comptage traite la complexité mesurée ; aucune optimisation de performance revendiquée (mesure NOT_RUN, hors objectif).

## Dépendances précises

| Item | Classe | Blocage | Fiche de recette ou question |
| --- | --- | --- | --- |
| H17 · F11 — réception V2 inter-dépôts (priorité gl | RUNTIME | 18 tests de contrat locaux PASS ; réception commune NOT_RUN faute d'identité OWNER/SERVICE et d'accès de déploiement sur la devbox. Responsable propriétaire et mainteneurs Compose/Site. | [docs/recettes/h17-v2.md](../recettes/h17-v2.md) |
| H13 / DAST-01/04/05 | RUNTIME | NOT_RUN : pas d'artefacts privés ni de réception worker/modèle sur la devbox. Propriétaire FastAPI après réception DAST-02/03. | [docs/recettes/h13-strix.md](../recettes/h13-strix.md) ; trace PR #603 et roadmap H13. |
| H10 — profils TrueNAS | RUNTIME | 5 tests et 24 sous-tests PASS ; accès hôte/OWNER absent, recette TrueNAS NOT_RUN. Responsable propriétaire Compose. | [docs/recettes/h10-profils.md](../recettes/h10-profils.md) |
| H16 — ESO/Talos et Keycloak OIDC | RUNTIME | 25 tests locaux PASS ; H10 non reçu, accès Keycloak/ESO absent. Responsable propriétaire Compose/FastAPI. | [docs/recettes/h16-identite.md](../recettes/h16-identite.md) |
| H04 — Deception Lab | RUNTIME | Garde de profil prouvée par les 5 tests H10 ; H10/H16 et confinement non reçus, simulation NOT_RUN. Responsable propriétaire Compose/OWNER. | [docs/recettes/h04-isolation.md](../recettes/h04-isolation.md) |

## Publication bloquée

- L2 exécutée : `bash scripts/agent-quality-gate.sh --fix` échoue avant les hooks, initialisation du dépôt GitLab `pre-commit-update` refusée par le proxy (403). Aucun contrôle contourné.
- L3 exécutée : `bash scripts/agent-publish.sh` échoue à l'initialisation des hooks GitHub (`Could not resolve host: github.com` dans l'environnement isolé). Les contrôles de base, diff destructif et modes exécutables passent ; L3 n'est pas validée. Le moteur continue d'afficher L3 NOT_RUN car son check rapide ne l'exécute pas : ce n'est pas un PASS.
- Le moteur refuse la publication en raison de la PR concurrente #606 sur `docs/engineering-roadmap.md` (ligne H16). Ne pas supprimer la consolidation requise ni publier hors garde. Responsable : mainteneur du dépôt pour coordonner #603/#606 ; coder reprend après résolution du chevauchement et disponibilité autorisée des hooks. Trace durable : PR #603 et sauvegarde produite par le moteur.
- H19 n'est pas repris dans cette passe : borne du moteur atteinte. Responsable coder à la prochaine passe, selon `docs/engineering-roadmap.md:25`, sans rejouer l'installation HAOS.
