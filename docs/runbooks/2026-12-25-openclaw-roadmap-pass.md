# Passe roadmap FastAPI — 25 décembre 2026

Item prioritaire : `PR_CHECK_ROUGE #660`, lot A1 / PT-01. Le préflight échoue avant les dépendances ; le hook `add-trailing-comma` reproduit une réécriture du test de sous-tâches (exit 1 avant, exit 0 après). Correction minimale, contrôles inchangés. Les tests ciblés de triage restent la preuve fonctionnelle ; la CI du nouveau HEAD reste à recevoir.

| Item | Classe | Blocage | Fiche de recette ou question |
| --- | --- | --- | --- |
| Diagnostic CI historique #660 et master | CODE | `gh run view 51689879186 --log-failed` vide ; lecture directe du journal refusée par le proxy (403, stockage GitHub Actions). Les métadonnées confirment l'échec du préflight, pas son message détaillé. | Coder : vérifier les contrôles du HEAD publié et poursuivre sur leurs annotations ; reproduction locale du hook disponible. |

| H13 / P2 | RUNTIME | Réception NOT_RUN : image et point de vue LAN/OWNER absents de la passe autonome ; 37 tests ZAP/RoutePolicy PASS, sans preuve de déploiement. | docs/recettes/h13-p2.md |

## Consolidation

- Statuts/preuves : A1 / PT-01 relie la correction de #660 ; le bilan vert historique du 24/12 ne masque plus le run master ultérieur rouge.
- Doublons : aucune nouvelle tâche OpenSpec pour un défaut de formatage ; les recettes historiques restent à leur emplacement.
- Priorité : recevoir le préflight corrigé avant HP-07 / DAST ; aucun refactoring artificiel pour une correction de virgule.
