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


## Première tranche implémentée

- `GET /federation/cloud-external-status` est une lecture de cache Cloud seulement ; 404 si désactivé/hors Cloud, 401 si mauvaise identité machine, 503 si aucun lot valide. Aucun appel réseau, ni nouvelle sonde, ni rafraîchissement à la lecture.
- Le producteur se greffe sur un refresh WAN existant ; seuls les résultats directs de la fenêtre courante sont exportés. Redis/mémoire, relay LAN et slots manquants ne sont pas comptés comme observations directes. Les axes non observés et les raisons de non-échantillonnage sont explicites ; aucun indicateur Tunnel/Policy n'est inventé.
- `CLOUD_EXTERNAL_STATUS_RELAY_ENABLED=true` est off par défaut ; `CLOUD_EXTERNAL_RELAY_READ_TOKEN` et `CLOUD_EXTERNAL_RELAY_SIGNING_KEY` sont deux secrets distincts dédiés (au moins 32 caractères). Ne pas les activer tant que le consommateur et le stockage durable ne sont pas livrés. Les lots sont bornés à 300 slots, 128 Kio et 4 500 s ; leur horodatage ne change pas à la lecture.
- Le validateur compare le lot signé à la révision et à toutes les identités de routes publiques du catalogue du consommateur ; le watermark du dernier lot fourni empêche le rejeu. La persistance transactionnelle, l'ordonnanceur TrueNAS, le contrôle d'egress, les scans négatifs autorisés, les preuves Cloudflare control-plane, version/image et l'UI comparative restent à implémenter. Aucun déploiement n'a été activé.


## Consommateur et projection (26/12/2026)

Le consommateur TrueNAS est derrière `CLOUD_EXTERNAL_STATUS_RELAY_CONSUMER_ENABLED` (false par défaut) et nécessite le relais forward autorisé vers l'origine Cloud canonique. Il effectue un seul GET après un POST réussi dans le créneau existant, sans redirection, proxy ni relance. La signature et les identités V2 sont vérifiées avant un CAS atomique Redis sur l'enveloppe signée. Aucun TTL Redis : le watermark subsiste après l'expiration du lot, qui reste historique. L'acceptation requiert AOF + `appendfsync always` ; RDB seul ne garantit pas la persistance du watermark après crash. La configuration du Redis partagé reste un arbitrage OWNER, pas une mutation automatique. Une erreur de stockage, clé, révision ou réponse conserve le dernier lot. Rotation de clé : réception spécifique du watermark à prévoir ; ne pas effacer l'ancien lot en silence.

L'endpoint health-board ajoute le champ `cloudExternalRelay` uniquement après validation d'une session OWNER, sans appel WAN ni sonde supplémentaire. Le cache d'agrégat partagé ne contient pas la projection OWNER ; les axes Cloud par service conservent leur âge d'origine et leur couverture, sans changer l'état local. La vue indique explicitement stale, refus attendu et non-échantillonné.
