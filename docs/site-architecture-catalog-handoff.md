# Contrat direct Backstage v2 — FastAPI ↔ Site Alban (pré-Keycloak)

Date : 2026-10-20. PR fastapi-sample #358 ; alignement sur **nabla-compose PR #265** et sur le parseur `nabla-site-alban/lib/homelabCatalogV2.ts` existant. **Aucun endpoint ou lecteur transitoire `/api/site/catalog/v1`**.

## Contrat unique

```http
GET /api/site/catalog/v2 HTTP/1.1
Host: fastapi-sample.fastapicloud.dev
Accept: application/json
X-Diagnostics-Key: <secret serveur uniquement>
```

La réponse suit exactement la forme canonique Backstage v2 :

```json
{
  "schemaVersion": 2,
  "model": "backstage",
  "catalogRevision": "sha256:<64 chiffres hexadécimaux>",
  "entities": [
    {
      "apiVersion": "backstage.io/v1alpha1",
      "kind": "Component",
      "entityRef": "component:default/api",
      "sourcePath": "apps/api/catalog-info.yaml",
      "metadata": {"name": "api", "title": "API"},
      "spec": {"type": "service", "dependsOn": ["resource:default/postgres"]}
    }
  ]
}
```

L'exemple n'est qu'une forme : les relations référencées doivent réellement exister dans le graphe. `catalogRevision` est le **hash de la source canonique complète**, calculé/contrôlé depuis les entités Backstage originelles de `nabla-compose`, **pas** le hash de la projection filtrée vers le site. Préserver `entityRef` et les relations Backstage ; ne pas revenir aux IDs ou `services[]` v1.

Le DTO serveur exclut explicitement les annotations, les descriptions privées, les URLs, IP, ports, preuves et secrets. Il conserve uniquement les identités, types, provenance portable Git, tags, deux labels de criticité, et les relations vers des références canoniques existantes. Les métadonnées **opérateur complètes** restent sur les routes OWNER avec vérification du CIDR.

### Santé V2 : observations distinctes

`GET /api/site/health/v2` conserve `services[{entityRef,state}]` et ajoute un tableau
`observations[{entityRef,state,source,freshness,ageSeconds}]` (âge facultatif).
Sur Cloud, la lecture est passive : tableau FastAPI en cache, relais TrueNAS signé
et révisionné, cache des sondes HTTP publiques. Aucun nouveau cycle de sondes privées.

- Une preuve de tableau encore valide prime ; sinon un relais TrueNAS frais
  (âge de la sonde + durée depuis le relais, inférieur à 900 s) remplit UNKNOWN.
- Le relais expiré est historique jusqu'à sa TTL, jamais un verdict courant.
- Une observation HTTP publique décrit uniquement l'accessibilité externe ;
  elle ne transforme pas un service inconnu en service opérationnel.
- L'identité est liée à la même révision ; le protocole historique du relais
  ne permet un rapprochement par nom que lorsqu'il est unique. Les IDs/refs
  explicites et ambigus ne sont jamais réattribués à un autre service.
- Les données brutes, adresses, URL, secrets et détails OWNER sont exclus.

## Source d'autorité et disponibilité

Le fournisseur est `https://raw.githubusercontent.com/AlbanAndrieu/nabla-compose/master/catalog/generated/entities.json`, fichier généré en PR Compose #265 (en attente sur `master`). `HOMELAB_CATALOG_V2_URL` peut pointer **temporairement** vers la branche de PR #265 pour une recette contrôlée, mais le schéma, le domaine, le dépôt et le chemin restent fixés ; les redirections HTTP et proxys ambiants sont refusés. Une fois #265 fusionnée, utiliser `master`. Aucun recours à `homelab-services.json`, `public/homelab-services.json` ou à une conversion v1 → v2. Cache uniquement des succès v2 vérifiés, max 300 s ; erreur upstream, source 404, schéma/empreinte/relations incohérents → HTTP 503 `no-store`. La disponibilité technique tant que #265 n'est pas fusionnée est donc volontairement **non assurée**.

## Adaptation nécessaire du site

1. Le serveur Next.js uniquement appelle `/api/site/catalog/v2` avec `process.env.DIAGNOSTICS_ACCESS_KEY` comme header `X-Diagnostics-Key`, `cache: "no-store"`, `redirect: "error"` et un timeout borné. Réutiliser **`parseHomelabCatalogV2` et `catalogV2ServiceViews`** déjà implémentés, sans nouveau parseur.
2. Retirer les chargements v1/fallback locaux dans `lib/homelabServices.ts`, et toute projection de fichiers statiques contenant IP internes/URL/ports. En cas de 401/403/404/503 ou réponse v2 invalide, afficher un état indisponible sans republier l'ancien catalogue.
3. Vercel reçoit une requête propriétaire **depuis l'IP du navigateur domicile** et effectue ensuite une sortie réseau depuis **une autre IP**, non à ajouter à `HOMELAB_TRUSTED_CIDRS`. Le nouvel endpoint est classé SERVICE, avec clé obligatoire, sans accès au catalogue brut. Aucun jeton dans React, `NEXT_PUBLIC_*`, HTML, URL, cache public ni logs. Le CIDR + identité propriétaire restent indispensables pour les routes diagnostics.
4. Vérifier EN/FR Architecture, les relations canoniques, le `catalogRevision` unique entre consommateurs, l'absence de fuite dans les bundles ou headers publics et l'indépendance des contrôles WAN FastAPI Cloud. Keycloak pourra ensuite remplacer la clé statique avec une identité machine OIDC distincte de l'identité humaine.

**Validation réelle : NON EFFECTUÉE** pour les configurations Vercel, Preview, déploiement production, Gatus/Prometheus ou sécurité des ports WAN. PR fastapi-sample conservée en Draft, sans fusion automatique.

## Routes HTTP v1 retirées après le cutover Site

Les anciens `/api/homelab-services` et `/api/public-homelab/v1` ont été **supprimés du routeur** ; `HOMELAB_V1_HTTP_ENABLED` a été retiré. Les pages `nabla-site-alban` consomment `/api/site/catalog/v2` et `/api/site/health/v2` avec une clé SERVICE côté serveur. En cas de panne, elles restent indisponibles plutôt que de réactiver une source v1.

`nabla/api/catalog_routes.py` reste nécessaire **en interne** pour `/sickz`, les sondes et la posture d'exposition : il projette directement le Backstage v2 vérifié, sans servir de route HTTP héritée. `/api/homelab-topology` reste protégé pour la page opérateur `/api/topology`. Depuis la PR #448, il lit `catalog/generated/operator-inventory.json` et refuse toute `catalogRevision` différente de celle du catalogue V2, ou toute `operatorRevision` dont l'empreinte ne correspond pas (`nabla/api/homelab_topology.py`). Il ne lit plus `service-topology.json`. Les sources v1 de `nabla-compose` restent opérationnelles tant que les derniers lecteurs **hors FastAPI** (TrueNAS, Gatus/Prometheus) n'ont pas migré et que la parité d'exposition n'est pas établie.

**Recensement des lecteurs V1 côté FastAPI, 17/12/2026 : aucun.** `rg 'services\.json|service-topology'` sur `nabla/` ne trouve que des commentaires. Le catalogue (`entities.json`) et l'inventaire opérateur portent la même révision. Reçu du même jour : voir [ci-dessous](#reçu-h17--révision-et-acl-17122026).

Le retrait des routes de Git n'est pas une preuve de déploiement Cloud ou TrueNAS. Vérifier les GET anonymes négatifs et les deux GET SERVICE authentifiés sur le SHA effectivement déployé.


## Graphe opérateur lié à Backstage v2 (19 novembre 2026)

`catalog/generated/operator-inventory.json` (Compose #416) remplace le GET distant
de `catalog/service-topology.json` : `catalogRevision` doit correspondre à
`entities.json`, `operatorRevision` garantit la cohérence du graphe natif et
`identityBindings` relie les lignes Compose à leurs références Backstage
explicites. Les nœuds opérationnels sans association ne sont pas inventés.
Le contrat HTTP OWNER `/api/homelab-topology` et sa projection publique
conservent le format du viewer, distinct du catalogue SERVICE v2. Le snapshot
embarquе les deux projections issues du même producteur; aucun fallback HTTP v1.

Déployer Compose #416 avant cette PR FastAPI. Vérifier les deux révisions du
graphe, les liens de topologie, les plans TrueNAS et les API SERVICE en production.
Les anciens JSON Compose sont conservés pour la fenêtre de rollback et les tests
de parité uniquement. Runtime NOT_RUN.

## Retrait du DTO catalogue V1 — PR FastAPI #473 (29 novembre 2026)

Le service de réconciliation utilise désormais **uniquement** le Backstage
`schemaVersion: 2` et ses `entities[*].x-nabla.runtime`. Le modèle interne
`RuntimeServiceCatalogV2` porte une révision SHA-256 et les seuls bindings
runtime utiles ; aucun schéma `services.json` V1 n'est accepté en entrée.

Retirés de FastAPI : `DeclaredServiceCatalog` (et son `version: 1`),
`DeploymentEnvironment`, `ServiceLifecycle`, `MonitoringTarget`, leurs
champs hérités, ainsi que `GET /api/homelab/declared-services`.
La route canonique `GET /api/site/catalog/v2` demeure le contrat SERVICE et
`GET /api/homelab/status` demeure le rapport de réconciliation OWNER/ops.
Les endpoints publics / de relais dont le chemin porte `v1` ne sont pas
nécessairement des **catalogues** V1 et ne doivent pas être retirés par
simple correspondance de chaîne.

`/api/homelab/status.schemaVersion = 1` et `topologyVersion = 1`
versionnent **la télémétrie du statut et le graphe opérateur** respectivement,
sans autoriser un fallback vers le catalogue plat V1. La migration de ces
contrats nécessitera la parité et les tests des consommateurs.

**Restes inter-dépôts à traiter séparément, sans suppression aveugle** :
`nabla-compose/catalog/services.json`, `catalog/service-topology.json`,
leurs générateurs et les lecteurs TrueNAS (kill switch, topologie, inventaires
et tests de parité). Ils restent employés par les outils d'exploitation.
Les archiver uniquement après bascule, tests fonctionnels, et absence de
références actives. `nabla-site-alban` n'utilise déjà plus l'endpoint
`/api/homelab/declared-services` dans son code applicatif.

**Critères de recette** : CI Python/CodeQL vertes, contrôle de l'absence de
l'ancien endpoint dans le routeur, V2 strict sur le runtime, validation du
`catalogRevision`, puis recette TrueNAS et Site Alban sur les SHA déployés.
La fusion Git ne constitue pas une preuve de recette runtime.

## Reçu H17 — OWNER authentifié, 19/12/2026 23:37Z

Jeton OWNER du propriétaire (device grant Keycloak `fastapi-sample-cli`, gardé en mémoire), workstation LAN. Reçu partiel : il ne vaut pas `ACCEPTED`.

| Vue | Version | `/api/homelab/versions` OWNER | `/api/homelab-topology` OWNER |
| --- | --- | --- | --- |
| FastAPI Cloud | 1.78.1 (`deployment_id` `ffe15415…`) | délai dépassé (> 30 s) | 200, `sha256:31df75db…` |
| FastAPI TrueNAS `:8091` | 1.78.0, `build_revision` `6507e1b2` | 200, `sha256:31df75db…` | 200, `sha256:31df75db…` |

- Même `catalogRevision` sur les vues OWNER qui répondent.
- `/api/site/catalog/v2` et `/api/site/health/v2` restent en 401 avec le jeton OWNER : ces routes attendent la clé Site, pas un jeton OWNER.
- **Cause du délai Cloud** (journaux Cloud) : le rapport attendait la lecture TrueNAS `app.query`, injoignable depuis le WAN (3 × ~10 s, `phase=connect stage=connection_reset`). Corrigé par #591 (attente bornée à 8 s, runtime marqué injoignable), servi par Cloud depuis 1.80.0.
- **Reste `NOT_RUN`** : nouveau reçu OWNER de `/api/homelab/versions` sur Cloud ≥ 1.80.0 (réponse < 10 s), digests d'image, rollback.

## Reçu H17 — même version FastAPI, 19/12/2026 00:12Z

Lecture seule (workstation LAN + SSH TrueNAS), sans clé. Reçu partiel : il ne vaut pas `ACCEPTED`.

| Vue | `catalogRevision` | Version servie |
| --- | --- | --- |
| Compose `master` `a30b62c0` | `sha256:f25e0403…` (référence) | — |
| FastAPI Cloud `/api/ui/services` | identique | 1.76.2 (Cloud ne fournit pas de SHA) |
| FastAPI TrueNAS `:8091/api/ui/services` | identique | 1.76.2, `build_revision` `61674957` |
| Site Alban `/api/homelab-catalog-v2` | identique | — |

- Cloud et TrueNAS servent désormais la **même version** (TrueNAS mis à jour de 1.74.3 vers 1.76.2 par `update-fastapi-sample.sh`, EXIT=0).
- **ACL négatives** : `/api/site/catalog/v2`, `/api/site/health/v2`, `/api/homelab/versions`, `/api/homelab-topology` → 401 sans clé sur Cloud et TrueNAS, 401 avec une clé invalide sur Cloud.
- **Reste `NOT_RUN`** : reçu OWNER authentifié sur 1.76.2 (jeton du propriétaire), digest d'image des deux FastAPI, comparaison `/api/homelab/versions` image/LTS, rollback.

## Reçu H17 — révision et ACL, 17/12/2026

Lecture seule depuis la workstation (LAN), sans clé. C'est un reçu partiel : il ne vaut pas `ACCEPTED`.

| Vue | `catalogRevision` = Compose `master` | Entités / services | Version servie |
| --- | --- | --- | --- |
| Compose `catalog/generated/entities.json` | référence | 238 entités | — |
| Compose `operator-inventory.json` | oui | 187 nœuds | — |
| FastAPI Cloud `/api/ui/services` | oui | 141 services | 1.73.1, `build_revision` absent (Cloud ne fournit pas de SHA) |
| FastAPI TrueNAS `:8091/api/ui/services` | oui | 233 services | 1.73.1, `build_revision` = `master` |
| Site Alban `/api/homelab-catalog-v2` | oui | 238 entités | — |

- **ACL négatives** : `/api/site/catalog/v2`, `/api/site/health/v2`, `/api/homelab/versions` et `/api/homelab-topology` répondent HTTP 401 sans clé, sur Cloud comme sur TrueNAS. `/api/site/catalog/v2` répond aussi 401 avec une clé invalide.
- **Projection publique du Site** : aucune adresse RFC 1918, aucun nom `*.int.albandrieu.com`, aucun port explicite dans les 112 Ko servis.
- **Instantané à froid** : `nabla/api/data/` portait encore une révision antérieure, dont des nœuds citaient `catalog/homelab-services.json` comme source. Il a été rafraîchi par `scripts/refresh-catalog-snapshot.sh` à la révision de `master`.
- **Couverture images et politiques (hors ligne, instantané `sha256:00282361…`)** : sur 154 entités `truenas-app`, 143 déclarent une image, dont 115 déterministes au sens de `/api/homelab/versions` (39 épinglées par digest) ; 28 restent `unknown` par construction (19 variables sans défaut, 9 tags flottants `latest`). Seules 7 entités portent `releasePolicy.ltsProduct` (grafana, grafana-loki, opensearch, prometheus, python, redis, traefik), toutes avec une image déterministe : la comparaison LTS ne couvre donc que 7 services, les autres restent `not_applicable`. Étendre `ltsProduct` relève de Compose.
- **Matrice OWNER du 17/12 (`/api/homelab/status`, clé diagnostics)** : LAN TrueNAS 1.73.1 → 401 sans clé ou avec une clé invalide, 200 avec la clé, outil MCP `get_homelab_status_api_homelab_status_get` OK ; FastAPI Cloud 1.74.0 → 401/401/200 (`runtimeUnknown=154`, observateur WAN attendu) mais `/mcp` 503 (`MCP_OPS_KEY` absente de l'environnement Cloud) ; `fastapi-sample.albandrieu.com` → 302 Cloudflare Access sur `/api/homelab/status`, y compris avec le jeton *monitor* : conforme, l'application Access `fastapi-sample-api` (`terraform/cloudflare/access.tofu` de Compose) n'admet sur `/api` que la politique humaine `nabla` et le jeton ZAP depuis la décision du 13/12, alors que `/v2/version` et `/mcp`, hors `/api`, passent avec le jeton *monitor* ; `sample.int.albandrieu.com` résout vers 172.17.0.24 mais Traefik répond 404. `catalogRevision` différente entre TrueNAS (`00282361…`) et Cloud (`fa0d0670…`) tant que TrueNAS n'est pas en 1.74.0.
- **OWNER Keycloak du 17/12 (device grant RFC 8628, client `fastapi-sample-cli`, realm `nabla`)** : FastAPI Cloud 1.74.0 → `/api/homelab/status` 200, `/api/homelab/versions` 200, `/api/site/catalog/v2` 401 (portée SERVICE refusée à l'OWNER, refus attendu) ; TrueNAS 1.73.1 → 401 sur les trois routes : `keycloak_owner_settings()` n'y est pas configuré (`KEYCLOAK_SERVER_URL`, `KEYCLOAK_REALM`, `KEYCLOAK_OWNER_SUBJECTS`, `KEYCLOAK_OWNER_CLIENTS` absents du `.env` runtime, non versionnés dans Compose). Correctif Compose (branche `feat/sample-keycloak-owner-20261217`) : URL et realm dans `apps/sample/compose.yml`, sujets OWNER matérialisés depuis Vaultwarden ; les clients gardent leur valeur par défaut.
- **Reste `NOT_RUN`** : GET SERVICE et OWNER authentifiés, identité hôte et image (digest) des deux FastAPI, comparaison `/api/homelab/versions` (image et LTS), rollback.
