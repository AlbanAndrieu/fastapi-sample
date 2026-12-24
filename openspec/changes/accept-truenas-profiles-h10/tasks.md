# Tâches — Profils TrueNAS et états Running — H10/RUN-01

## 1. Résidus à réceptionner

- [ ] 1.1 Recevoir inventaire Apps/VM/crons/ZFS, capacité, dépendances et version des services dans Compose.
- [ ] 1.2 Valider TP-06/TP-07, redémarrage, App désactivée, rollback et non-réactivation.
- [ ] 1.3 Renseigner appId Gatus dans Compose et constater la correspondance sur image FastAPI réelle.
- [ ] 1.4 Recetter UI OWNER Running et unmappedNotRunning ; conserver le reçu API existant du 17/12.

## 2. Validation et clôture

- [x] 2.1 Valider ce changement avec `openspec validate accept-truenas-profiles-h10 --strict` (CLI épinglé dans `openspec/tooling`). Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.
