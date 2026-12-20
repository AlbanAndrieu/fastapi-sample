# Couverture des sondes et provenance — guide opérateur

**Canonique (28/11/2026).** [Historique des vagues et diagnostics d'octobre–novembre](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/runbooks/cloud-probe-evidence-coverage.md). Ne pas recopier des snapshots de CI ici.

## Trois périmètres différents

| Chiffre | Signification et contrat |
| --- | --- |
| **Services déclarés** (`/api/ui/services`) | Inventaire public Backstage V2, éventuellement historique : 217 services ont été constatés le 28/11, **pas** un indicateur intemporel |
| **Checks chargés** (`/healthz`, UI OWNER) | Éléments du tableau de santé local. « All 24 » n'est pas le nombre de services du catalogue |
| **Probe slots éligibles** (`/api/health-board`) | Cibles activées et éligibles au cycle de sondes ; `known / eligible` est une couverture de preuve, `healthy / eligible` n'est pas le pourcentage de services disponibles |

Ne jamais comparer un total Cloud avec un total OWNER TrueNAS provenant d'une autre API, d'un autre instant ou d'un autre scope.

## Interprétation des états

- `fresh` : preuve datée récente et de même portée ; **`stale`** : ancienne observation visible en historique neutre ; **`pending`** : collecte en attente, aucun vert fabriqué.
- `OK` / `WARN` / `FAIL` : source confirmée et état correspondant. `UNKNOWN` inclut les entrées sans observation. `SCHEDULED` = hors fenêtre attendue, violet et hors des échecs.
- `DENIED` (Access 302/401/403), `NOT_RUN`, `NO_SAMPLE`, `STALE` ou absence de Redis ne signifient pas `DOWN`. pfSense retiré : badge rose `Retired`, hors incidents, Freebox edge active.
- Compter provenance, identité, dernière observation, TTL et portée avant toute promotion d'un statut.

## Services inactifs relayés à Cloud

Cloud ne voit pas les services déclarés mais non déployés sur TrueNAS (`not_deployed`, lifecycle `retired`/`deprecated`) : seule l'instance TrueNAS les observe et les retire déjà de sa vue publique. Le relais signé transporte donc l'état `inactive`, et Cloud retire les services concernés de `/api/ui/services`.

Ordre de déploiement :

1. Déployer sur Cloud une release qui accepte `inactive`. Un Cloud plus ancien rejette le payload entier dès qu'il contient un état inconnu.
2. Ensuite seulement, mettre `TRUENAS_SERVICE_STATUS_RELAY_SEND_INACTIVE=true` dans l'environnement TrueNAS (nabla-compose), puis redémarrer l'app.
3. Réception : au prochain créneau, le total Cloud de `/api/ui/services` baisse du nombre d'inactifs, et `scripts/compare-ui-services.py --fail-on-gap` ne signale plus ces services comme absents côté TrueNAS.

## Détails de sonde relayés à Cloud

Sans détails, Cloud ne reçoit qu'un état et un âge par service. La page opérateur TrueNAS affiche bien plus d'informations. Le lot signé (schéma `v: 1`) accepte donc, par ligne, des champs optionnels. Ce sont uniquement des énumérations et des entiers bornés :

| Clé | Contenu |
| --- | --- |
| `http` | statut HTTP, de 100 à 599 |
| `ms` | latence entière, de 0 à 120000 |
| `tls` | certificat TLS de confiance, booléen |
| `direct`, `lan` | verdict de la sonde directe et de la sonde LAN |
| `runtime` | état du conteneur TrueNAS |
| `lifecycle` | `planned` ou `disabled` |
| `schedule` | `night` |
| `exposure` | `public` ou `internal` |

Aucun texte libre ne passe : pas d'IP, d'URL, de port, de nom d'hôte ni de message d'erreur. Cloud rejette tout le lot (422) si une clé inconnue ou une valeur hors borne apparaît. Les détails n'altèrent jamais l'état ni la fraîcheur : une preuve périmée reste « stale », et une panne relayée reste rouge. Si le corps dépasse `MAX_BODY`, le producteur retire les détails avant de retirer des lignes.

Ordre de déploiement : un Cloud plus ancien rejette toute clé en plus de `id/state/age`.

1. Déployer sur Cloud une release qui accepte ces détails. Un ancien producteur reste accepté tel quel.
2. Ensuite seulement, mettre `TRUENAS_SERVICE_STATUS_RELAY_SEND_DETAIL=true` côté TrueNAS (nabla-compose), puis redémarrer l'app.
3. Réception : sur `/api?operator=1&ui_full=1` côté Cloud, les lignes « via Relay » du fan-out affichent HTTP, la latence et le détail direct/LAN/conteneur.

Avec la même option, le lot porte aussi la clé optionnelle `images`. Chaque entrée contient `ref` (entityRef complet), `image` et `age` : l'image du conteneur observée par TrueNAS, lue sur un runtime frais et pour la même révision du catalogue.

- **Images acceptées** : publiques et épinglées (tag ou `@sha256`). Un registre privé (IP, nom LAN, `hôte:port`), `localhost`, une variable ou une image non épinglée est refusé.
- **Plafond** : `MAX_BODY` passe à 64 Kio. Au-delà, les images et les détails sont retirés avant les lignes.
- **Usage sur Cloud** : la section 📦 Versions s'en sert comme version observée, marquée « via Relay » avec son âge.
- **Garde-fous** : une image relayée de 15 min ou plus est `stale`, jamais un pass. La version déclarée vient toujours du catalogue V2 : déclarée ≠ observée.
- **Réception** : le compteur « unverified » de la section 📦 Versions baisse sur Cloud.

**Préflight d'ancienneté côté producteur** : le relais n'accepte plus un
`age_seconds` absent, booléen, négatif, non numérique ou non fini
comme un instantané âgé de zéro seconde. Une valeur fractionnaire est
**arrondie à l'entier supérieur** avant d'être signée. Si l'âge est
invalide ou supérieur au TTL, aucune ligne `inactive` n'est émise ;
les observations actives sans horloge propre ne sont pas relayées.
Le contrat empêche de masquer un service Cloud sur une hypothèse
d'âge, sans inventer de nouvelle source de vérité. Les régressions
ciblées sont dans `tests/unit/test_public_status_relay_age.py`.
La recette réelle doit prouver l'âge, la révision du catalogue et
l'identité de l'image des deux côtés avant d'activer le drapeau.

## Recette ciblée H05

1. Inspecter `GET /api/ui/services` et conserver `catalogRevision`, `boardState`, effectifs. Les cinq états doivent totaliser les lignes `services`.
2. Vérifier même SHA/identité du runtime côté Cloud et TrueNAS ; ne pas inventer des sondes Cloud vers LAN.
3. En OWNER uniquement, lire `GET /api/health-board` et `homelab.probe_summary` (`public` / `internal`). Contrôler `eligible`, `evidence.known`, `generated_at`, `age_seconds`, `refreshing`. Séparer `not_executed` des échecs réels.
4. Après sommeil Cloud, vérifier cache Redis signé et reprise autonome : les nombres d'un ancien instantané sont explicitement historiques, jamais un vert actuel.
5. Pour les sources Prometheus/Gatus, remonter aux métriques ou à la sonde d'origine. Une réponse `HTTP FAILED` Gatus et l'état d'un endpoint Uptime Kuma sont deux preuves distinctes ; ne pas propager un échec sans lien de dépendance.

Comparaison hors ligne (CODED, `uv run pytest -q tests/unit/test_compare_ui_services.py`) : enregistrer les deux réponses `/api/ui/services` puis `python3 scripts/compare-ui-services.py cloud.json truenas.json` (somme des cinq états, écarts de services et d'état, révision). `--expect-total 26` impose le nombre de services publics ; `--require-same-revision` sort en code 1 si `catalogRevision` diffère (écarts alors non comparables) ; `--require-fresh` sort en code 1 si un `boardState` n'est pas `fresh` (données `stale`/`pending` après réveil non réceptionnables) ; `--fail-on-gap [--explained NOM]` sort en code 1 tant qu'un service est absent d'un côté ou qu'un état diffère (écart à expliquer) ; `--max-age-seconds N` sort en code 1 si `probe_cache.age_seconds` d'un côté est absent (jamais assimilé à 0) ou supérieur à N, et le rapport expose `provenance` (`source`, `ageSeconds`) par côté.

```bash
curl -fsS --max-time 10 https://fastapi-sample.fastapicloud.dev/api/ui/services |
  jq '{boardState, catalogRevision, total:(.services|length)}'
```

**Préflight H05 renforcé (12/12)** : la comparaison refuse les documents JSON
à clés dupliquées, les nombres non finis et les noms non canoniques.
Utiliser `--require-live-catalog` pour interdire les catalogues
`bootstrap-snapshot` lors de la recette ; `--require-provenance` vérifie
la présence d'une source non vide et d'un âge fini ≥ 0 dans les exports
**enrichis autorisés**. Le endpoint public `/api/ui/services` ne publie
pas `probe_cache` : cette option doit donc échouer sur ses réponses brutes,
sans justifier l'ouverture de nouveaux champs privés. Pour la provenance,
collecter une attestation OWNER séparée, avec identité du runtime, SHA,
âge et point de vue. Les options ne certifient ni la signature d'une source
ni l'état du déploiement.

```bash
python3 scripts/compare-ui-services.py cloud.json truenas.json \
  --require-same-revision --require-fresh --require-live-catalog \
  --expect-total 26 --fail-on-gap
# Seulement avec deux exports de preuve autorisés contenant probe_cache :
#   --require-provenance --max-age-seconds 120
```

**Fin de réception :** archive de preuve datée avec environnement, SHA/image, révision, source, refus, âge, comptes cohérents et client autorisé. Voir [recette accueil](home-operations-transition.md), [contrôle de télémétrie](fastapi-observability-acceptance.md) et [transition Freebox](freebox-edge-cutover-20261121.md).

## Relais reçu mais non appliqué — 16/12

Le 15/12 à 21:03 : 2 écarts ok↔warn (Plumber). Le 16/12, après le relais de
08:00 : 27 puis 32 écarts, alors que les deux côtés sont `fresh` et sur la
même révision. TrueNAS a envoyé le relais (`sent`), puis le Cloud l'a accepté
(202, même processus, sans redémarrage), mais ne l'applique pas. Un Cloud
peut être `fresh` avec ses seules sondes publiques. Ce `fresh` ne prouve donc
pas qu'un relais a été reçu.

Preuves ajoutées :

- `/api/ui/services` côté Cloud expose `relayRows` (0 sans relais) et
  `relayAgeSeconds` (absent sans relais) ; hors Cloud, les deux restent `null` ;
- journaux `public_status_relay_rows` (TrueNAS, lignes envoyées et lignes de
  la vue) et `public_status_relay_accepted` (Cloud, lignes reçues) ;
- `compare-ui-services.py --max-cloud-relay-age 900` échoue sans relais
  appliqué ou si le relais est trop vieux.

**Résolu le 16/12 (1.71.2 des deux côtés)** : le relais est appliqué. Relais
de 21:00 : 203 lignes = 108 états connus + 95 `inactive`, soit toute la vue
TrueNAS (aucune ligne écartée par `wake_once`).

## Fidélité du relais et écarts expliqués — 16/12 21:14

- **Fidélité** : chaque état de la vue Cloud égale le verdict `truenas-relay`
  que le Cloud détient (109 services relayés, 0 écart). Contrôle reproductible :
  `compare-ui-services.py … --relay-fidelity cloud-health-v2.json entities.json`
  (`/api/site/health/v2` Cloud avec `X-Diagnostics-Key`, catalogue canonique
  `nabla-compose/catalog/generated/entities.json` de la même révision).
- **Piège de mesure** : à la première requête après expiration, le board
  TrueNAS répond `stale` avec tous les services `unknown`, puis `fresh`. Relire
  TrueNAS jusqu'à `boardState=fresh` (et passer `--require-fresh`) ; les
  mesures de 21:03 (24 écarts) et 21:13 (108) en étaient faussées.
- **Écarts restants entre vues fraîches** (10, plus Dozzle seulement côté
  Cloud) : le Cloud montre l'échantillon TrueNAS de 21:00 ; TrueNAS change
  ensuite lui-même. Entre 20:36, 21:00, 21:14 et 21:40, TrueNAS a basculé
  ok↔warn pour ClickHouse, Langfuse Web/Worker, MinIO, KaraKeep, 2FAuth,
  TrueNAS, et Dozzle entre visible et `inactive`. Ce ne sont pas des défauts
  Cloud.

- **Cause des bascules ok↔warn** : sur TrueNAS, 40 des 100 sondes LAN restaient
  `not-executed` (`unobserved_slots` identiques d'un cycle à l'autre). Un
  service public RUNNING sans sonde interne tombe alors en `warn`, et ses
  dépendants aussi (Langfuse ← ClickHouse/MinIO). La fenêtre de rotation
  suivait l'horloge par tranches de 30 s alors que les rafraîchissements, à la
  demande, arrivent toutes les ~60 s : 2 × 37 = 74 ≡ −15 (mod 89), soit 12 à 15
  nouveaux services par cycle au lieu de 37. Correctif : curseur avancé à chaque
  rafraîchissement (`select_probe_subset`), amorcé par l'horloge après un
  démarrage à froid. Preuve attendue après déploiement TrueNAS :
  `probe_summary.internal.unobserved_slots` vide et `evidence.coverage_percent`
  proche de 100.

Recette à retenir : `--relay-fidelity` vert, puis comparaison des deux vues
**juste après** un relais (`--max-cloud-relay-age 900 --require-fresh`) ; les
écarts restants s'expliquent par l'historique TrueNAS entre le relais et la
mesure. Résiduel : stabilité ok↔warn des sondes TrueNAS (owner FastAPI/Compose
selon la source de la sonde). `sample.int.albandrieu.com` est retiré le 20/12 :
`scripts/diagnose-homelab-dns.py` ne le teste plus par défaut ; l'enregistrement
Pi-hole résiduel est supprimé côté nabla-compose (DNS Sync).

**Projection Cloud à titres ambigus (correctif logiciel à recevoir)** : une
collision de titres Backstage ne doit plus invalider tout le relais signé.
Seuls les titres ou identifiants non uniques sont exclus de la correspondance
vers la vue publique ; les autres restent éligibles, y compris les verdicts
`inactive`. Les tests synthétiques du lecteur Cloud sont dans
`tests/unit/test_ui_public_services.py` ; aucune identité, URL ou donnée
OWNER supplémentaire n'est exposée. Cette correction ne prouve pas encore
la cause exacte des écarts observés le 16/12. Pour l'accepter, comparer
le SHA réellement servi, `relayRows`, les noms non ambigus attendus et les
écarts du comparateur sur deux observations datées. Les contrôles de
fraîcheur et l'activation TrueNAS restent inchangés.

## Historique de réception H05 — 09/12 (non actuel)

| **H05 · F03/F09** — FastAPI (projection), Compose (collecte) | **Couverture et cohérence Cloud ↔ TrueNAS**. #481, #500 (comparateur fail closed : `--require-same-revision`, `--require-fresh`, `--fail-on-gap`), #522 (`--max-age-seconds` exige un âge de sonde frais, limite finie ≥ 0 ; `--expect-total` > 0 et `--explained` exige `--fail-on-gap`; provenance `source/ageSeconds`) et #506 (versions/LTS/Renovate OWNER) fusionnées, `CODED/TESTED` hors ligne. **Propriétaires** : FastAPI pour comparaison et recette, Compose pour observations TrueNAS. **Recette 09/12** : même `catalogRevision` ; TrueNAS `ae500555` fresh 148 ; Cloud 1.61.3 stale hors créneau, 222 dont 74 inactifs non filtrés. **Blocages** : Cloud ne filtre pas les inactifs (lignes `not_deployed` du board TrueNAS absentes du relais) ; Compose doit émettre `runtime.image` et un mapping `releasePolicy.ltsProduct` vérifié. | Au SHA déployé, lire `GET /api/ui/services` après veille et retour réseau ; enregistrer `boardState`, `catalogRevision`, date, `source`/âge de chaque observation et somme exacte des cinq classes d'état. Comparer **26 services publics** Cloud/TrueNAS et expliquer chaque écart (lifecycle, visibilité, sonde, révision). [Recette H05](#recette-ciblée-h05). |

Un âge booléen, négatif, non numérique ou non fini est une preuve absente ;
le comparateur émet `ageSeconds: null` et échoue avec `--max-age-seconds`.
Un `boardState` non textuel est un document invalide (code 2). Les comptes
et écarts sont calculés depuis le même index de services validés. Aucun
changement de route, de sonde ou de déploiement n'est nécessaire.
