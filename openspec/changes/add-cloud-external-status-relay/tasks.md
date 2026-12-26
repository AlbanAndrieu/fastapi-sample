# Tâches — H05/H17 Relay inverse

- [x] 1.1 [CODE] Réutiliser le snapshot WAN existant, définir DTO versionné, validation des IDs/révision, axes et couverture ; tests négatifs de cible privée, données relayées et fuite de secrets.
- [x] 1.2 [CODE] Réutiliser primitives de signature/cache bornées avec audience et identités séparées ; tests rejeu, lot périmé, mauvaise clé, double ID et défaut de stockage.
  - [x] Producteur Cloud en cache mémoire et endpoint GET dédié, désactivés par défaut ; signature directionnelle et validateur de lot avant stockage.
  - [x] Tests hermétiques : signature direction opposée/mauvaise clé, audience, révision, doublons, expiration et rejeu à partir du dernier lot.
  - [x] Persistance atomique du lot signé et watermark Redis (CAS, aucune expiration), relecture après redémarrage applicatif ; fail-closed sans AOF + fsync always. Tests de contrat ajoutés ; validation Python CI et durabilité TrueNAS restent à réceptionner.
- [x] 1.3 [CODE] Implémenter la lecture sortante TrueNAS, cadence/cache opt-in, preuve d'âge d'origine, budget et rollback ; aucun endpoint public supplémentaire côté TrueNAS.
- [x] 1.4 [CODE] Projeter les deux points de vue dans la vue OWNER sans déplacement des cartes ; tester divergences, expected denial, absence et stale.
- [ ] 2.1 [OWNER] Réception Compose des identités machine, secret directionnel dédié, contrôle egress, circuit de lecture seul et choix de cadence compatible coût/fraîcheur.
- [ ] 2.2 Vérifier sur images et SHA déployés la correspondance des services, la couverture/exclusions et l'absence de boucle ou de réveil induit ; consigner les preuves et NOT_RUN restants.


## Reçu de développement — 26/12/2026

- CODED : lecture GET sortante bornée après un POST forward réussi (zéro second ordonnanceur, aucun réveil à l'UI), Redis signé CAS et projection OWNER séparée.
- TESTED : 192 tests UI Node et 45 tests pytest ciblés (relais, frontière OWNER, contrats UI) PASS ; Ruff check/format et Biome check des fichiers modifiés PASS ; quality gate intégrale et CI à recevoir.
- RUNTIME_WAIT : stockage Redis TrueNAS AOF + fsync always à vérifier/recevoir (ne pas modifier le Redis partagé implicitement) ; clés distinctes, egress et images compatibles avant activation. Le flag reste désactivé.
- Recette [OWNER] : LAN opérationnel / WAN HTTP fail, refus Access attendu, absence de slot, lot expiré, redémarrage Redis, rejeu, révision divergente et absence de nouveaux réveils. Aucun DEPLOYED ni ACCEPTED.
