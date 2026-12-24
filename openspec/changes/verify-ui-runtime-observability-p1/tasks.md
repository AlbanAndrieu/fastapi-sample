# Tâches — UI OWNER, reprise et observabilité — RUN-01/F01/F06/F02/F08/H14/F07

## 1. Résidus à réceptionner

- [ ] 1.1 Recetter première visite, retour mobile après veille, reconnexion et cache pending/stale/scheduled en navigateur autorisé.
  - [x] 1.1a [CODE] Reprise réseau sans changer d'onglet : l'accueil Cloud ne relisait plus après son unique relance à 15 s, et `/api` ignorait le retour du réseau s'il suivait de moins de 5 s un échec. Corrigé (`home-operations.js`, `api-public-services.js`), CODED/TESTED.
  - [x] 1.1b Première visite anonyme, bureau et mobile (Pixel 7 émulé), Cloud 1.93.0, 24/12/2026 00:25 UTC, `scripts/check-public-ui-browser.mjs` : cinq états = total (138), aucun appel OWNER, ni erreur ni débordement ; réseau coupé → tout `UNKNOWN`, aucune panne. Reçu global `FAIL` (22/24) : les deux reprises de 1.1a ; 24/24 avec les fichiers du correctif (`--local-assets`), qui n'est pas une preuve de déploiement.
  - [ ] 1.1c Après fusion : `node scripts/check-public-ui-browser.mjs --base-url https://fastapi-sample.fastapicloud.dev` → `verdict: PASS`, `assets: deployed`.
  - [ ] 1.1d **RUNTIME_WAIT (LAN)** TrueNAS : même commande avec `--base-url http://172.17.0.24:8091`. Restent hors script : veille d'un vrai téléphone, états `pending`/`scheduled` réels et session OWNER.
- [ ] 1.2 Valider le rendu OWNER de RUN-01 sur image réelle, Running True/False/Unknown et unmappedNotRunning.
- [ ] 1.3 Mesurer cold/warm/revisit, coût Redis, RAM/I/O et phases de démarrage sans créer de probes LAN.
- [ ] 1.4 Rapprocher CPU/RAM/ZFS et Prometheus avec l'inventaire hôte/service et les sources datées.

## 2. Contrôle et clôture

- [ ] 2.1 Valider `openspec validate verify-ui-runtime-observability-p1 --strict` avec le CLI épinglé.
- [ ] 2.2 Enregistrer les reçus datés au SHA et à l'image exacts ; ne pas archiver tant que le déploiement et l'acceptation restent NOT_RUN.

Les changements de code déjà fusionnés n'ont pas à être réimplémentés.
