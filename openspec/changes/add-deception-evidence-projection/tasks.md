# Tâches — Restitution des preuves privées du Deception Lab

## 1. Résidus à réceptionner

- [ ] 1.1 [TP-08] Conserver DTO/preview déjà codé ; intégrer reçus d'isolation/ressource/rollback provenant de Compose, sans mutateur de profil ; tests de révision/fraîcheur/absent/invalide. **BLOCKED (24/12)** : le contrat d'événements HP-07 de [Compose #766](https://github.com/AlbanAndrieu/nabla-compose/pull/766) est publié, mais les reçus distincts d'isolation/ressource/rollback TP-08 restent à spécifier côté Compose (complete-deception-profile 1.2/1.5/1.7). Ne pas les inventer côté FastAPI. Rétablir `[CODE]` seulement quand leur schéma versionné existe.
- [x] 1.2 [HP-07] Implémenter validation/ACL OWNER de la projection d'événements agrégés, tests de refus 401/403 et rejet d'un payload brut ; jointure entityRef/catalogRevision. **CODED/TESTED hors ligne (24/12)** sur le contrat v1 de Compose (`config/security/deception/evidence.schema.json`, #766) : `GET /api/homelab/deception-evidence`, absent d'OpenAPI, lit le dernier reçu privé et recalcule empreinte, cohérence et statut. Recette : 2.x.
- [ ] 1.3 [HP-07/TP-08] Réutiliser UI OWNER existante pour profils/états/raisons d'arrêt et mesures du lab, sans nouveaux endpoints publics ; recette indépendante après déploiement autorisé.
  - [ ] 1.3a [CODE] HP-07 : raccorder la projection privée #655 à l'UI OWNER existante, états absent/invalide/périmé/révision divergente/non qualifié et refus ACL couverts hors ligne ; ne pas afficher de preuve brute ni de résultat d'acceptation/activation. Aucun montage ni activation requis pour ces tests.
  - [ ] 1.3b TP-08 : compléter le rendu isolation/ressources/rollback seulement après 1.1 ; vérifier HP-07/TP-08 sur un déploiement autorisé après les reçus 2.x.

## 2. Recette de 1.2 (NOT_RUN, attend l'accès SSH TrueNAS et un run autorisé)

Sans montage, la route répond `NOT_RUN` : la déployer avant la recette est sans effet.

- [ ] 2.1 TrueNAS : le conteneur FastAPI tourne sous l'UID 999, donc le répertoire et les reçus doivent lui appartenir. `sudo install -d -m 0700 -o 999 -g 999 /mnt/cpool/deception/evidence`, puis lancer l'importeur Compose sous cet UID (`sudo -u '#999'`), sur un export dont il est propriétaire. Ne jamais élargir les droits pour contourner un refus.
- [ ] 2.2 Nabla-compose, App `sample`, **après 2.1** (sinon Docker crée le répertoire avec de mauvais droits) : monter `/mnt/cpool/deception/evidence:/run/nabla-deception/evidence:ro`, sur l'observateur TrueNAS seul ; FastAPI Cloud reste sans montage.
- [ ] 2.3 Au SHA vérifié par `/v2/version`, `GET /api/homelab/deception-evidence` : 401 sans authentification, 403 avec la clé diagnostics seule, 200 en session OWNER.
- [ ] 2.4 En session OWNER : `NOT_RUN` avant l'import ; après l'import, `QUALIFIED` ou `UNQUALIFIED`, comme l'a affiché l'importeur ; `CATALOG_DRIFT` après une nouvelle révision du catalogue, sans résultat affiché. `acceptance_verified` reste `false` : la levée de `BLOCKED` ne dépend pas de cette route.
- [ ] 2.5 Retour arrière : retirer le montage et redéployer ; la route revient à `NOT_RUN`. Les reçus restent en place.

Les gates et reçus historiques restent dans la roadmap ; ne cocher qu'avec preuve au périmètre de la tâche. Aucune activation implicite.
