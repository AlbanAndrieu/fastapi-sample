# Tâches — Profils DAST externe/interne — H13/F10

## 1. Implémentation hors ligne

- [x] 1.1 [CODE] Contrat unique de scope, cible, point d'observation et adaptateur
  ZAP/Nuclei/Strix ; refus des cibles non approuvées, réutilisation des scopes
  du runner externe.
- [x] 1.2 [CODE] Adaptateur ZAP interne opt-in, garde Docker et préflight,
  configuration sans jeton Access, réutilisation des règles FAIL, reçus séparés.
- [x] 1.3 [CODE] Déclarer la fixture isolée et jetable dans Compose ; tester la
  configuration statique sans démarrer d'image ni déployer.
- [x] 1.4 [CODE] Enrichir les résumés ZAP TrueNAS et fixture ; distinguer 429
  observé, rapport reçu et absence de preuve ; conserver les findings.
- [x] 1.5 [TEST] Tests hermétiques de scope, refus CI, réseau, membres,
  fixture, préflight, absence de secrets, politique ZAP et rapports (19 tests).
- [ ] 1.6 Propager le contrat aux reçus et à l'agrégation DefectDojo.
  - [x] 1.6a [CODE] Reçus Cloud/TrueNAS par surface, empreinte du rapport,
    run/tentative/SHA GitHub, 429 observées et état de politique ; refuser
    l'artefact collecteur lorsque l'une des cinq surfaces manque, est
    incomplète ou ne correspond pas au reçu. Conserver les parties
    expurgées pour triage ; 9 tests hermétiques PASS.
  - [ ] 1.6b [CODE] Engagements par profil côté collecteur Compose, sans
    nouvel importeur et sans importer les preuves synthétiques dans
    l'engagement externe. Réception négative de clôture sur run incomplet
    en 2.4 ; aucun changement d'engagement réel dans cette passe.
- [ ] 1.7 [CODE] Adapter Nuclei interne et Strix au worker DAST-02 approuvé,
  réutiliser le lecteur SARIF et le contrat DAST-03, sans chemin externe agentique.

## 2. Réception différée (NOT_RUN)

- [ ] 2.1 Réceptionner le worker workstation : isolation egress/DNS, images
  préchargées et digest, démarrage/migrations de la fixture jetable, préflight,
  tests de refus et nettoyage ; confirmer les conditions des routes authentifiées.
- [ ] 2.2 Comparer la même version d'application et la même politique ZAP
  externe/interne ; compter les 401/403/429, couverture et véritables findings,
  sans déduire une causalité depuis les seuls codes HTTP.
- [ ] 2.3 Corréler les 429 de production avec les événements Cloudflare
  (heure, Ray ID, règle) et la couverture. Compose ne proposera de dérogation
  à la limitation de débit que si nécessaire, avec revue/rollback.
- [ ] 2.4 Réceptionner les preuves privées, les engagements DefectDojo, le SHA,
  le digest et l'absence de clôture sur scan incomplet. Ne clôturer qu'après
  réception selon H13.
- [ ] 2.5 Valider la spécification avec le CLI OpenSpec épinglé (strict) et les
  gates du dépôt sur le SHA de la livraison.

État : 1.1–1.5 et 1.6a CODED/TESTED (hors ligne) ; démarrage de fixture, scan réel,
validation OpenSpec strict, CI complète, déploiement et réception NOT_RUN.
Propriétaires : FastAPI (contrat, reçus), Compose (bordure et corrélation),
workstation (worker et recette). Aucune action homelab dans cette passe.
