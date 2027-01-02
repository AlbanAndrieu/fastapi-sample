# Conception — Navigation commune et profil

## Architecture

- Partager une source déclarative de destinations et un composant minimal
  (HTML rendu côté serveur, CSS et module JavaScript servis localement), adapté
  aux vues `/`, `/api` et `/api/topology`. Ne pas ajouter de framework UI.
- Menu burger à gauche, marque/lien Accueil au centre ou à gauche, action
  Profil/Connexion indépendante et visible à droite. Entrées : Accueil,
  Catalogue de services, Topologie, Santé/diagnostics lorsque la route est
  accessible, API Docs ; Démo historique seulement lorsque le mode existant
  l'autorise. Inventorier les destinations présentes avant modification et
  conserver les routes, ancrages, paramètres et restrictions existants.
- La navigation est un disclosure natif ou équivalent accessible (véritable
  bouton, `aria-expanded`, `aria-controls`, focus visible, Échap, retour du
  focus, fermeture au choix ou clic extérieur). Sans JS, les destinations et la
  connexion doivent rester accessibles. Utiliser les assets/palette existants.
  Aucun nouvel appel de sonde lors de l'ouverture du menu.

## Profil et session

`GET /api/ui/session` est le signal serveur de session : le booléen
`authenticated` représente l'autorisation OWNER, pas une identité utilisateur
complète. Le contrat courant ne renvoie pas de nom ni de jeton Keycloak.
Afficher « Profil » / « Session propriétaire » sans inventer d'identité ; si
un affichage nominatif devient nécessaire, le traiter séparément par projection
minimale côté serveur approuvée. Le mode `readOnlyDiagnostics` ne vaut pas
connexion. En cas d'état inconnu ou d'échec, rester public, sans afficher de
données privées. Ne pas confondre Cloudflare Access et cookie OWNER local.

- Anonyme : bouton « Connexion » ouvre le flux existant
  `/api/ui/session/keycloak/login`, avec indication neutre si non disponible.
  En cas d'accès de secours permis par la politique existante, offrir
  « Accès de secours » dans le menu profil et conserver le formulaire protégé ;
  ne jamais demander ou mémoriser une clé dans le navigateur.
- Connecté : profil, accès Diagnostics, changer de compte
  (`/api/ui/session/keycloak/login?switch=1`) et déconnexion
  (`POST /api/ui/session/logout` same-origin). Suivre uniquement une URL de fin
  de session attendue et validée ; si Access est toujours actif, ne pas annoncer
  une révocation globale. Purger immédiatement les preuves OWNER lors de
  la perte de session, sans supprimer les données publiques.
- Le retour Keycloak actuel est `/api?operator=1&ui_full=1` ; conserver ce
  retour ou autoriser une liste fermée de destinations locales pour revenir à
  l'accueil. Aucun redirect arbitraire, aucun callback ouvert. Réutiliser
  Authorization Code + PKCE, state, cookies HttpOnly/Secure/SameSite, restrictions
  d'origine, réseau, issuer et sujet. Ni log ni stockage navigateur de jeton,
  clé ou télémétrie privée ; aucun changement de durée/rôle de session.
- Réutiliser la vérification de session existante ou une requête bornée sur
  chargement/reprise/auth ; pas de polling indépendant ou appel Keycloak
  supplémentaire, pas de refresh de sondes déclenché par le menu.
- Les contrôles existants dans les panneaux deviennent secondaires ou sont
  retirés quand leurs actions sont accessibles depuis le profil. Ne pas
  supprimer la garde serveur ni le mode public en lecture seule.

## Déploiement et retour arrière

Lot de présentation réversible ; rollback du composant/asset, sans changement
d'IdP, de cookie ou d'API publique. Réception à froid, à chaud, mobile, desktop,
Cloud et TrueNAS au SHA déployé ; pas d'acceptation inférée des fixtures.
