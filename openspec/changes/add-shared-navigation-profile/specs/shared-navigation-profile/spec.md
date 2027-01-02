## ADDED Requirements

### Requirement: Navigation commune accessible

Les vues d'entrée SHALL présenter la même navigation burger et un contrôle
Profil/Connexion distinct en haut à droite. Les destinations SHALL conserver
leurs routes, conditions et droits existants ; le bouton Actualiser SHALL
rester une action de page.

#### Scenario: Navigation sur mobile et desktop

- **WHEN** la personne arrive sur l'accueil, le catalogue ou la topologie
- **THEN** le burger liste les destinations disponibles, sans débordement à
  320 px ni lien privé rendu public ; le profil est accessible sans ouvrir le burger
- **AND** Tab, Entrée/Espace et Échap permettent ouverture, navigation et
  fermeture avec focus restauré ; sans JS, les liens restent utilisables.

#### Scenario: Navigation pendant un rafraîchissement

- **WHEN** les observations sont rafraîchies alors que le menu est ouvert ou fermé
- **THEN** le menu, son état et son focus sont préservés, aucune sonde
  supplémentaire n'est lancée, et les drill-downs/filtres gardent leur état.

### Requirement: Point d'entrée unique de session

Le profil SHALL tirer l'état OWNER du contrat serveur, distinguer la lecture
publique de l'autorisation et centraliser les actions existantes, sans
remplacer Keycloak ni modifier la politique d'accès.

#### Scenario: Session anonyme ou Keycloak indisponible

- **WHEN** la session est absente, expirée ou non vérifiable
- **THEN** l'en-tête propose Connexion, renvoie vers l'OIDC existant si
  disponible et conserve les données publiques
- **AND** l'accès de secours n'est proposé que selon les conditions existantes ;
  absence de jeton, de clé ou de donnée OWNER dans le DOM public.

#### Scenario: Session autorisée et changement de compte

- **WHEN** le serveur confirme une session OWNER
- **THEN** Profil présente les actions autorisées, dont Diagnostics,
  Changer de compte et Déconnexion, sans inventer de nom ni afficher de jeton
- **AND** le login forcé, le callback PKCE et les refus d'issuer/sujet étranger
  continuent de respecter les contrôles existants.

#### Scenario: Déconnexion ou expiration

- **WHEN** la session est fermée, expire ou est refusée par le serveur
- **THEN** les données privées et les contrôles OWNER sont purgés et la vue
  publique demeure ; le logout est same-origin
- **AND** une session Cloudflare Access restant active est distinguée de la
  session locale ; aucune déconnexion globale n'est affirmée sans preuve.

### Requirement: Sécurité et coût inchangés

Le composant SHALL NOT introduire de token/clé dans le stockage navigateur,
d'accès OWNER public, de redirection arbitraire ou de nouvelle boucle de polling.

#### Scenario: Demande non autorisée ou redirection externe

- **WHEN** un client anonyme invoque un endpoint OWNER ou fournit une destination externe
- **THEN** les refus de politique, PKCE/state, origine et accès réseau demeurent
  effectifs et aucune redirection externe arbitraire n'est suivie.
