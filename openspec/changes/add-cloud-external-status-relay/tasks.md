# Tâches — H05/H17 Relay inverse

- [x] 1.1 [CODE] Réutiliser le snapshot WAN existant, définir DTO versionné, validation des IDs/révision, axes et couverture ; tests négatifs de cible privée, données relayées et fuite de secrets.
- [ ] 1.2 [CODE] Réutiliser primitives de signature/cache bornées avec audience et identités séparées ; tests rejeu, lot périmé, mauvaise clé, double ID et défaut de stockage.
  - [x] Producteur Cloud en cache mémoire et endpoint GET dédié, désactivés par défaut ; signature directionnelle et validateur de lot avant stockage.
  - [x] Tests hermétiques : signature direction opposée/mauvaise clé, audience, révision, doublons, expiration et rejeu à partir du dernier lot.
  - [ ] Persistance atomique du dernier lot et de son watermark côté TrueNAS, y compris redémarrage et erreur de stockage.
- [ ] 1.3 [CODE] Implémenter la lecture sortante TrueNAS, cadence/cache opt-in, preuve d'âge d'origine, budget et rollback ; aucun endpoint public supplémentaire côté TrueNAS.
- [ ] 1.4 [CODE] Projeter les deux points de vue dans la vue OWNER sans déplacement des cartes ; tester divergences, expected denial, absence et stale.
- [ ] 2.1 [OWNER] Réception Compose des identités machine, secret directionnel dédié, contrôle egress, circuit de lecture seul et choix de cadence compatible coût/fraîcheur.
- [ ] 2.2 Vérifier sur images et SHA déployés la correspondance des services, la couverture/exclusions et l'absence de boucle ou de réveil induit ; consigner les preuves et NOT_RUN restants.
