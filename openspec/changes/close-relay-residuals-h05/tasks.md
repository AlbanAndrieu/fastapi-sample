# Tâches — Résidus du relais TrueNAS/Cloud — H05/F03/F09

## 1. Résidus à réceptionner

- [x] 1.1 Conserver le reçu H05 109/109 du 18/12 comme ACCEPTED, sans dupliquer son code (mesure du 16/12, décision OWNER du 18/12 consignée dans la roadmap). Les incidents ultérieurs restent des résidus distincts 1.2/1.4.
- [ ] 1.2 Au prochain incident réel, rapprocher public_status_relay_storage_failed des reçus émission/acceptation/application par SHA.
  - [x] 1.2a Incident du 24/12/2026, créneau de 02:00 UTC, Cloud 1.93.0, même `catalogRevision` : `relayRows` 194 → 86, `ok` 95 → 9, `unknown` 28 → 116. Les 11 verdicts restants sont tous des cibles des sondes légères de Cloud : le lot ne portait donc très probablement aucun état actif. Ce n'est pas l'échec Redis de #575 : le lot a été accepté.
  - [x] 1.2b [CODE] Cause du remplacement : `no_evidence` était évalué après l'ajout des lignes `inactive` (`SEND_INACTIVE=true`), donc jamais atteint, et le créneau ne réessayait pas. Corrigé côté producteur et côté Cloud (422 `no_active_evidence`, le lot précédent reste et vieillit) ; CODED/TESTED. Une panne générale (`fail`) remplace toujours le lot.
  - [x] 1.2c Récidive partielle le 24/12/2026 : lot de 03:00 UTC normal (195 lignes, 94 `ok`), lot de 04:00 à 138 lignes (27 `ok`, 84 `unknown`), même `catalogRevision`. Écarté par calcul : un tableau vide après délai dépassé donnerait 2 lignes `inactive`, pas 86 ; les tableaux étaient donc réconciliés, mais sans verdict pour une grande partie des services. Lot de 05:00 UTC presque rétabli : 189 lignes, 71 `ok`, 29 `warn` (13 à 03:00), 32 `unknown`. Lot de 06:00 UTC rétabli : 195 lignes, 95 `ok`, 11 `warn`, 27 `unknown`.
  - [x] 1.2d [CODE] Chute de plus d'un quart des états actifs : `partial_evidence`, le créneau réessaie 5 min plus tard et ce second relevé fait foi (`nabla/api/public_status_relay_coverage.py`). Un service en panne est relayé en `fail` et ne compte pas comme une chute. CODED/TESTED.
  - [ ] 1.2e **RUNTIME_WAIT (LAN/SSH)** Cause côté TrueNAS, non établie : `sudo docker logs --since 2026-12-24T01:55:00Z --until 2026-12-24T04:10:00Z fastapi-sample 2>&1 | grep -E 'public_status_relay_(rows|wake)|homelab snapshot deadline|health board snapshot|startup'`. Lire `candidates`, `matched` et `filtered_*` aux trois créneaux : `candidates` faible → sondes ou runtime TrueNAS sans réponse (charge nocturne à vérifier) ; `filtered_state_mismatch` ou `filtered_unobserved` élevés → tableau changé entre la vue et sa relecture.
  - [ ] 1.2f Après déploiement : à la prochaine chute, `public_status_relay_wake result=partial_evidence` (ou `no_evidence`) `attempt=1`, puis second essai, et `relayRows` conservé sur Cloud entre les deux.
- [x] 1.3 [OWNER] Obtenir une décision explicite pour nabla-compose#627, version compatible et rollback avant SEND_INACTIVE=true (fusionné le 14/12 ; Cloud ≥ 1.67.0 requis, 1.91.1 servi le 23/12 avec 193 lignes relayées ; rollback `false`).
- [ ] 1.4 Comparer Cloud et TrueNAS après relais avec relayRows/relayAgeSeconds et les cinq états, sans inventer de preuve.

## 2. Validation et clôture

- [x] 2.1 Valider ce changement avec `openspec validate close-relay-residuals-h05 --strict` (CLI épinglé dans `openspec/tooling`). Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.
