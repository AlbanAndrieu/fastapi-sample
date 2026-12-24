# Tâches — Résidus du relais TrueNAS/Cloud — H05/F03/F09

## 1. Résidus à réceptionner

- [ ] 1.1 Conserver le reçu H05 109/109 du 18/12 comme ACCEPTED, sans dupliquer son code.
- [ ] 1.2 Au prochain incident réel, rapprocher public_status_relay_storage_failed des reçus émission/acceptation/application par SHA.
  - [x] 1.2a Incident du 24/12/2026, créneau de 02:00 UTC, Cloud 1.93.0, même `catalogRevision` : `relayRows` 194 → 86, `ok` 95 → 9, `unknown` 28 → 116. Les 11 verdicts restants sont tous des cibles des sondes légères de Cloud : le lot ne portait donc très probablement aucun état actif. Ce n'est pas l'échec Redis de #575 : le lot a été accepté.
  - [x] 1.2b [CODE] Cause du remplacement : `no_evidence` était évalué après l'ajout des lignes `inactive` (`SEND_INACTIVE=true`), donc jamais atteint, et le créneau ne réessayait pas. Corrigé côté producteur et côté Cloud (422 `no_active_evidence`, le lot précédent reste et vieillit) ; CODED/TESTED. Une panne générale (`fail`) remplace toujours le lot.
  - [ ] 1.2c **RUNTIME_WAIT (LAN/SSH)** Pourquoi TrueNAS n'avait aucun verdict actif à 02:00 UTC : `sudo docker logs --since 2026-12-24T01:55:00Z --until 2026-12-24T02:10:00Z fastapi-sample 2>&1 | grep -E 'public_status_relay_(rows|wake)|startup'`. Lire `candidates`, `matched` et `filtered_*` : `candidates=0` → tableau `fresh` sans verdict ; `filtered_state_mismatch` ou `filtered_unobserved` élevés → vue et tableau désaccordés.
  - [ ] 1.2d Après déploiement : au prochain lot sans état actif, `public_status_relay_wake result=no_evidence attempt=1`, puis second essai, et `relayRows` inchangé sur Cloud.
- [x] 1.3 [OWNER] Obtenir une décision explicite pour nabla-compose#627, version compatible et rollback avant SEND_INACTIVE=true (fusionné le 14/12 ; Cloud ≥ 1.67.0 requis, 1.91.1 servi le 23/12 avec 193 lignes relayées ; rollback `false`).
- [ ] 1.4 Comparer Cloud et TrueNAS après relais avec relayRows/relayAgeSeconds et les cinq états, sans inventer de preuve.

## 2. Validation et clôture

- [ ] 2.1 Valider ce changement avec `openspec validate close-relay-residuals-h05 --strict` (CLI épinglé dans `openspec/tooling`).
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.
