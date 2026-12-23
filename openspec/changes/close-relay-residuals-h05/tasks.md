# Tâches — Résidus du relais TrueNAS/Cloud — H05/F03/F09

## 1. Résidus à réceptionner

- [ ] 1.1 Conserver le reçu H05 109/109 du 18/12 comme ACCEPTED, sans dupliquer son code.
- [ ] 1.2 Au prochain incident réel, rapprocher public_status_relay_storage_failed des reçus émission/acceptation/application par SHA.
- [x] 1.3 [OWNER] Obtenir une décision explicite pour nabla-compose#627, version compatible et rollback avant SEND_INACTIVE=true (fusionné le 14/12 ; Cloud ≥ 1.67.0 requis, 1.91.1 servi le 23/12 avec 193 lignes relayées ; rollback `false`).
- [ ] 1.4 Comparer Cloud et TrueNAS après relais avec relayRows/relayAgeSeconds et les cinq états, sans inventer de preuve.

## 2. Validation et clôture

- [ ] 2.1 Valider ce changement avec `openspec validate close-relay-residuals-h05 --strict` (CLI épinglé dans `openspec/tooling`).
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.
