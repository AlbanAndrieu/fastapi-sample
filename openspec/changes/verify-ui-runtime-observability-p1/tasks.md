# Tâches — UI OWNER, reprise et observabilité — RUN-01/F01/F06/F02/F08/H14/F07

## 1. Résidus à réceptionner

- [ ] 1.1 Recetter première visite, retour mobile après veille, reconnexion et cache pending/stale/scheduled en navigateur autorisé.
- [ ] 1.2 Valider le rendu OWNER de RUN-01 sur image réelle, Running True/False/Unknown et unmappedNotRunning.
- [ ] 1.3 Mesurer cold/warm/revisit, coût Redis, RAM/I/O et phases de démarrage sans créer de probes LAN.
- [ ] 1.4 Rapprocher CPU/RAM/ZFS et Prometheus avec l'inventaire hôte/service et les sources datées.

## 2. Contrôle et clôture

- [ ] 2.1 Valider `openspec validate verify-ui-runtime-observability-p1 --strict` avec le CLI épinglé.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
