# Tâches — Réception inter-dépôts Backstage V2 — H17/F11

## 1. Résidus à réceptionner

- [ ] 1.1 Collecter quatre reçus datés du même déploiement, digests réels, entityRef, catalogRevision et identité hôte.
- [ ] 1.2 Comparer /api/homelab/versions en OWNER à l'image déployée et inventorier les entrées sans digest/LTS côté Compose.
- [ ] 1.3 Vérifier ACL négatives, divergences de révision, lecteurs V1 inter-dépôts et rollback documenté.
- [x] 1.4 [OWNER] Obtenir la réception OWNER datée avant toute suppression V1 (catalogue V2 accepté par le propriétaire le 23/12/2026 ; 1.1 à 1.3 restent à recevoir).

## 2. Validation et clôture

- [ ] 2.1 Valider ce changement avec `openspec validate receive-catalog-v2-h17 --strict` (CLI épinglé dans `openspec/tooling`).
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.
