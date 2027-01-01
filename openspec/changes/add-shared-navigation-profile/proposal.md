# Proposition — Navigation commune et profil Keycloak (UI-NAV-01)

## Why

L'accueil `/` (`templates/index.html`) et `/api` (`nabla/api/ui.py`)
affichent des actions de navigation différentes. La connexion Keycloak se trouve
dans le panneau de diagnostic OWNER. Sur mobile, ces actions occupent la largeur
utile et imposent de chercher le lien de connexion.

## What Changes

- En-tête partagé : bouton burger en haut à gauche, nom de l'application,
  bouton « Connexion » ou « Profil » en haut à droite.
- Regrouper les destinations existantes sans changer leurs URLs ; conserver
  « Actualiser » comme action contextuelle de l'accueil.
- Remplacer les boutons et liens de connexion dispersés par une entrée unique
  dans le profil ; conserver Keycloak/OIDC, le changement de compte, la
  déconnexion et le mécanisme de secours autorisé.
- Préserver l'accès public, la frontière OWNER et les états de sondes existants.

## Capabilities

### New Capabilities

- `shared-navigation-profile` : navigation accessible commune et point d'entrée de session.

### Modified Capabilities

Aucune capacité d'authentification acceptée n'est remplacée ; seules la
présentation et l'intégration navigateur évoluent.

## Impact

FastAPI : `templates/index.html`, `nabla/api/ui.py`, vue topologie, assets
locaux et `nabla/api/owner_ui_session.py` si nécessaire. Réutiliser
`GET /api/ui/session`, le login Keycloak et le logout same-origin. Pas de
modification du realm, de l'exposition WAN ni de déploiement implicite.
Articuler avec F01/F06 et H16 sans dupliquer leurs recettes.
