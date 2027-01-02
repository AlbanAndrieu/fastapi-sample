# Tâches — UI-NAV-01

## 1. Implémentation offline

- [ ] 1.1 [CODE] Recenser routes et conditions réelles dans accueil, API et
  topologie ; extraire une navigation commune avec menu burger et contrôle
  Profil/Connexion indépendant. Tester mobile 320/375/768 px, desktop, zoom,
  clavier, Échap, focus, état actif, liens, ancrages et fallback sans JS.
- [ ] 1.2 [CODE] Centraliser les actions de session existantes dans Profil ;
  réutiliser les endpoints et la vérification d'état, gérer anonyme, OWNER,
  lecture seule, erreurs, changement de compte, logout et expiration.
  Conserver l'accès de secours protégé et les refus réseau/origine/PKCE.
- [ ] 1.3 [CODE] Ajouter les régressions UI/contrats Python/JS : aucune
  duplication de login, aucun flash OWNER, aucune régression des drill-downs
  ou de la reprise, aucun secret en DOM/localStorage, aucune sonde ou
  polling supplémentaire ; exécuter `just ui-quick` et tests d'auth ciblés.
- [ ] 1.4 [CODE] Valider `openspec validate add-shared-navigation-profile --strict`
  avec CLI épinglé, puis gates natives au SHA exact.

### Preuves de la passe du 2027-01-02

- CODED : navigation unique dans les trois gabarits ; liens natifs, focus et
  Échap ; profil commun avec lecture de session bornée, sans nouveau polling.
- TESTED (local, snapshot du HEAD) : tests Node ciblés et contrats de rendu
  Python ; formatage/lint ciblés. Voir la PR #684 pour les résultats exacts.
- NOT_RUN : `just ui-quick`, validation stricte CLI et recette Chromium
  (binaire absent). Les cases restent ouvertes jusqu'à validation complète
  des gates et des critères ci-dessus.

## 2. Réception

- [ ] 2.1 **RUNTIME_WAIT (OWNER)** Après déploiement autorisé Cloud/TrueNAS,
  constater sur mobile et desktop la connexion, le changement de compte,
  la déconnexion, le retour public, l'accès aux menus et la conservation des
  diagnostics. Enregistrer preuve UTC, SHA/image, coûts et rollback.
  Aucun accès LAN/OWNER dans la préparation documentaire. DEPLOYED/ACCEPTED NOT_RUN.
