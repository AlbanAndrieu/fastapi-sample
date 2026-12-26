# Conception — deux points de vue, un seul catalogue V2

## Architecture et frontières

```text
TrueNAS (LAN) -- lot interne signé existant --> FastAPI Cloud
TrueNAS (LAN) <-- GET sortant du lot WAN signé -- FastAPI Cloud
```

La flèche de données WAN est inverse, mais la connexion part de TrueNAS. Aucun endpoint TrueNAS public additionnel. Le producteur Cloud réutilise les snapshots externes déjà collectés (`/sickz`, santé, evidence Cloudflare) ; ne jamais republier les lignes `via Relay`, ni scanner le LAN depuis Cloud. Les informations Tunnel/Access issues du plan de contrôle sont distinctes d'une observation client. Un service déclaré non externe n'est soumis à un test négatif que si le catalogue autorise un nom public explicite, sans résolution de cible privée ou redirection hors périmètre.

## Contrat et sécurité

- Nouveau schéma directionnel `cloud-external-status/v1` : `catalogRevision`, identifiant canonique du service, vantage `fastapi-cloud`, version/image, batch ID, date UTC d'origine, couverture/slots et état de chaque axe (`pass`, `warn`, `fail`, `denied`, `not_run`, `not_applicable`, `unknown`). Aucun hôte LAN, IP privée, URL de jeton, en-tête sensible, corps HTTP, secret ou exception brute.
- Réutiliser les primitives bornées et tests du Relay existant, mais employer une clé de signature dédiée à cette direction, et une authentification machine dédiée en lecture seule. Pas de réutilisation de token OWNER, ni de jeton dans un paramètre URL. TLS validé ; signature sur schéma/direction/audience/horodatage et contenu canonique, contrôle de taille, IDs, doublons, révision, horloge et rejeu avant stockage. Laisser le dernier lot valide en cas d'erreur, marquer stale avec son âge d'origine.
- Compter la couverture WAN indépendamment du LAN, ne pas promouvoir `DENIED`, `NOT_RUN`, `UNKNOWN` ou stale en panne ni en succès. Une panne externement observée reste rouge même si le service est sain en LAN. Un bypass OIDC explicitement déclaré n'est pas un échec Access ; le simple plan Terraform ne vaut pas preuve `Enforced`. Le token est testé seulement sur une route explicitement prévue à cet effet, sans transmettre de secrets dans les preuves.
- Garder le cache/index WAN distinct de celui du Relay interne. Le consommateur n'effectue pas de requête par carte ni de fan-out ; cadence proposée horaire, TTL de fraîcheur proposé de 4 500 s (cadence + marge), à ajuster selon le rythme du producteur et le budget avant activation. Respecter le budget Cloud et ne pas réveiller Cloud à l'ouverture de l'UI. Authentification et stockage fail-closed ; rollback par drapeau désactivé, aucune suppression de lot historique.

## Recette et responsabilités

FastAPI : contrats et tests hermétiques, intégrité, comparaison UI fixe et erreur de stockage. Compose : coffre, contrôle réseau et configuration opérateur. Recette après H17 : même révision, horodatage réel, source WAN, cas LAN OK/WAN KO, identité inconnue, politique déclarée mais non vérifiée, clé erronée, lot expiré et absence de boucle. Les reçus distinguent CODED, TESTED, DEPLOYED et ACCEPTED.
