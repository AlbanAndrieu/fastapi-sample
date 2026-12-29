# Tâches — Réception CTEM/SAST/DAST et crypto — H13/F10

## 1. Résidus à réceptionner

- [ ] 1.1 Vérifier montages privés RO, UID et droits 0600, puis ACL négatives 401/403/429.
- [ ] 1.2 Exécuter deux cycles SARIF/DefectDojo avec réimport, déduplication et réouverture indépendamment contrôlés.
- [ ] 1.3 Recetter ZAP 10023/40018, Nuclei, Trivy, Prowler et les sondes SSH/TLS/PQC par environnement sur SHA réel.
  - [x] 1.3a ZAP sur `master` `3e1139dd`, 23/12/2026 22:57–23:05 UTC ([run 51457974234](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/51457974234)) : 10023 et 40018 absents de tous les rapports, TrueNAS via Access (racine, `/api`, OpenAPI active) et Cloud (`/api`, OpenAPI active) ; aucune alerte HIGH. **Limite** : image TrueNAS servie pendant le scan non relevée.
  - [x] 1.3b [CODE] Politique ZAP Cloud inopérante : l'action épinglée n'ajoutait pas `-c` (fichier sans règle `IGNORE`), donc 10021/10023/40018/90020 `FAIL` ne pouvaient pas bloquer. `-c` explicite et test de contrat. TrueNAS (`zap_access_scan.py`) n'était pas touché.
  - [x] 1.3c [CODE] 10020, 10021 et 10063 corrigés par `nabla/security_headers.py` (toutes les réponses, une route garde sa valeur plus stricte). HSTS laissé à la bordure TLS : le LAN est en HTTP et `.dev` est préchargé.
  - [x] 1.3g [CODE] [Run 51561572063](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/51561572063) (`08075ec8`, 24/12/2026) : `-c` présent, 0 `FAIL`, 10020/10021/10063/10023/40018/90020 absents, politique Cloud verte ; job rouge car le scan actif avait aussi visité `http://` et `zap_minimize.py` refusait tout le rapport. Origine `http://` rattachée à `https://`, sans perdre une alerte HIGH ; rapport réel rejoué. CODED/TESTED.
  - [x] 1.3d ZAP Cloud vert avec `-c`, 0 `FAIL`, 10020/10021/10063 absents, rapport DefectDojo produit ([run 51569565305](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/51569565305), `584b7315`, 24/12/2026 ; Cloud en 1.95.0 à 10:58 UTC). Les 100 réponses 5xx du premier scan étaient toutes des 503 « clé absente ».
  - [ ] 1.3h TrueNAS, scan vert aussi : version servie pendant le scan non relevée (**RUNTIME_WAIT**, `/v2/version` depuis le LAN).
  - [ ] 1.3e TrueNAS : 25 réponses 5xx (règle 100000) sans code connu. Le prochain reçu porte `statuses` ; 503 = clé absente (cas des 27 de Cloud), 500 = défaut à corriger, à lire dans les journaux Apps depuis le LAN (**RUNTIME_WAIT**).
  - [x] 1.3i [CODE] Le reçu TrueNAS expurgé donnait la règle bloquante sans la route : alerte impossible à trier. `zap_access_scan.py` publie `locations` (méthode, route, nom du paramètre) pour les seules alertes HIGH ou `FAIL` ; identifiants, valeurs, requête, charge et preuve restent masqués. CODED/TESTED.
  - [x] 1.3j Trier 40018 (HIGH, confiance moyenne, 1 instance) sur l'OpenAPI TrueNAS, [run 51576455169](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/51576455169), deux tentatives sur deux, 24/12/2026 ; absente du run 51569565305 et de Cloud. **Probable faux positif, non prouvé** : aucun SQL construit depuis une entrée dans `nabla/`, et `/api/items/{item_id}` et `/api/health-board?refresh=` rejettent hors ligne 14 charges (422/404). Règle maintenue bloquante. Sortie : route lue dans `locations` du prochain scan `master`, puis correction, ou faux positif démontré sur cette route.
    Le vert du [run 51592778929](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/51592778929) ne prouve rien : ZAP y est `skipped`. Le [run 51619665610](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/51619665610), SHA `bdeac5f5`, 24/12/2026, a réellement exécuté ZAP TrueNAS (job 159553010361, racine/API/OpenAPI `exit=0`) et Cloud (job 159553010475, 0 `FAIL` web et OpenAPI) ; les deux jobs et le rapport DefectDojo sont SUCCESS. 40018 bloquante n'est donc pas reproduite sur ce passage ; aucune route fautive isolée ni faux positif démontré. Garder la tâche ouverte pour surveillance/reproduction et tri si elle réapparaît, sans modifier la règle. L'image TrueNAS scannée n'est pas attestée.
    25/12 : master `51644291085` rouge (politique ZAP TrueNAS), cause non établie ; lecture des journaux refusée depuis la devbox. 37 tests ZAP expurgé/RoutePolicy PASS rapportés hors ligne. Réception ACL/image et import DefectDojo NOT_RUN : attendre des reçus autorisés (règle, route, code HTTP, image/SHA, dédoublonnage), sans demande opérateur ni nouveau scan par la passe distante.
    **28/12 : faux positif démontré**, route enfin connue ([run 52378828334](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/52378828334)) : `POST /auth/jwt/login`, champs `username` et `scope`. Sans clé, la garde répond 401 avant toute requête SQL. Rejeu local, ZAP 2.17.0 : avec la clé, 65 réponses 400, charges reçues par PostgreSQL comme paramètres liés, 0 erreur SQL, 0 alerte ; sans limite de débit, 0 alerte ; avec une limite imitant la règle Cloudflare « Leaked credential check » (5 requêtes en 10 s), 40018 réapparaît sur les mêmes champs. ZAP envoyait le mot de passe `ZAP`. `zap_access_scan.py` envoie maintenant une valeur aléatoire : 229 réponses 429 avant, 0 après. Règle toujours bloquante. Le lien avec Cloudflare en production reste déduit (429 dans le reçu, règle dans `nabla-compose`) : **RUNTIME_WAIT**, prochain ZAP `master`.
  - [x] 1.3k [CODE] Un scan rouge était oublié au push suivant s'il ne touchait pas l'application. Le classement compare maintenant au dernier run vert et relance tous les scans si cette base est introuvable ; `zap_access_scan.py` déclenche ZAP. CODED/TESTED ; preuve GitHub reçue après #658 : [run 51619665610](https://github.com/AlbanAndrieu/fastapi-sample/actions/runs/51619665610), SHA `bdeac5f5`, deux jobs ZAP SUCCESS (non SKIPPED) et rapport DefectDojo SUCCESS. Ceci ne prouve pas l'import réel dans DefectDojo.
  - [ ] 1.3f Restent Nuclei, Trivy, Prowler et SSH/TLS/PQC par environnement.
  - Profils DAST bordure/application et réception des 429 : [contrat dédié](../add-dast-scan-profiles/tasks.md), sans dérogation WAF automatique.
- [ ] 1.4 Conserver le rollback et les refus sans dégrader les contrôles de sécurité.

## 2. Validation et clôture

- [x] 2.1 Valider ce changement avec `openspec validate receive-ctem-crypto-h13 --strict` (CLI épinglé dans `openspec/tooling`). Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.

- [ ] 2.3 Publier en lecture seule le rapport CTEM agrégé dans un répertoire isolé
  accessible à l'UID 999 de FastAPI, avec renouvellement atomique et sans jeton,
  rapport brut ou élargissement des droits du répertoire DefectDojo ; recevoir
  les scans TLS/SSH/PQC frais sur TrueNAS. L'absence de montage est NOT_RUN.
- [ ] 2.4 Alimenter les compteurs Critical/High par scanner depuis un agrégat validé
  de DefectDojo, avec run/engagement vérifiés ; pas de zéro synthétique ni de nouvelle
  collecte réseau automatique sans approbation. Afficher les absences distinctement.
