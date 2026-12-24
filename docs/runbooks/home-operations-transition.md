# Operations Overview — affichage et recette de l'accueil `/`

**Runbook canonique, 28/11/2026.** La migration historique des capteurs fictifs, les métriques et les anciens essais sont [conservés dans Git](https://github.com/AlbanAndrieu/fastapi-sample/blob/64462bf225706dda86ad759b535aa1c9c6e4ff9e/docs/runbooks/home-operations-transition.md). Cet emplacement contient uniquement la recette opérateur. La météo de démonstration demeure sous `/demo/sensors` si activée.

## Contrats de données et de sécurité

| Zone | API | Règle |
| --- | --- | --- |
| Statut public et « Répartition des états » | `GET /api/ui/services` | `schemaVersion=2`, `model=public-service-overview` ; même réponse pour les cartes et le graphique, sans requête supplémentaire |
| Session OWNER | `GET /api/ui/session` | Même origine ; ne déverrouille jamais seule les données privées |
| Sondes, CPU, ressources, sécurité | `/api/health-board`, `/api/topology-telemetry`, `/api/home/appliance/pulse` | Appelées seulement avec session OWNER confirmée ; contrôle serveur autoritaire |
| Historique Prometheus | `GET /api/home/metrics/history?window=1h|24h|7d` | Données réelles (jamais fictives) ; inconnu si absence de série |

Une sonde absente, périmée ou refusée n'est pas une panne. `fresh` autorise des couleurs actuelles ; `stale` ou cache historique impose le gris, même si d'anciens comptes OK sont présents ; `pending` rend tous les états inconnus. `scheduled` (violet) = hors fenêtre, pas `fail`. Les cinq compteurs **OK, WARN, FAIL, SCHEDULED, UNKNOWN** doivent totaliser les services déclarés ; le graphique doit montrer une barre non vide dès qu'un total positif est présent, et une explication textuelle sinon. L'interface affiche les effectifs et pourcentages, lisibles sur mobile et par lecteur d'écran.

## Recette navigateur — public

1. Ouvrir `/` sans clic sur « Actualiser », sur Cloud puis TrueNAS. Contrôler six cartes, la barre, les cinq états, leur effectif et le total ; vérifier console et requêtes `/api/ui/services`.
2. Charger un instantané `fresh` avec un état `scheduled`. La barre affiche ses segments réels et une légende chiffrée, sans changement des autres états.
3. Simuler `pending` puis `fresh` : inconnus à 100 % pendant la préparation, puis rafraîchissement autonome borné. Aucun ancien OK ne doit être présenté comme actuel.
4. Redémarrer une instance Cloud (scale-to-zero) ou revenir après plusieurs heures : l'ancien inventaire peut s'afficher en gris avec la mention « historique », puis revalidation. Vérifier `catalogRevision`.
5. Simuler API indisponible, 401/403, `sessionStorage` indisponible et zéro service : la zone distribution affiche une raison (jamais un rectangle silencieusement vide). Les refus sont distincts des outages.
6. Sur téléphone, vérifier la distribution, le wrapping des pourcentages et la navigation clavier/screen reader. Aucun style inline dépendant d'un CDN.

Exemple de lecture **sans secret** sur Cloud (le résultat HTTP seul n'est pas une preuve de fraîcheur) :

```bash
curl -fsS --max-time 10 https://fastapi-sample.fastapicloud.dev/api/ui/services |
jq '{boardState, catalogRevision, total:(.services|length),
    counts:(.services|group_by(.state)|map({state:.[0].state,count:length}))}'
```

Rejouer les contrôles anonymes automatisables (première visite, mobile, coupure et reprise réseau, WebMCP), sans secret :

```bash
node scripts/check-public-ui-browser.mjs --base-url https://fastapi-sample.fastapicloud.dev
```

## Recette OWNER — TrueNAS

- Autoriser volontairement les diagnostics via `/api?operator=1&ui_full=1` ; vérifier `/api/ui/session` et la permission serveur. Sans session propriétaire, les endpoints privés doivent rester refusés.
- Comparer `health-board.homelab.probe_summary` aux **sondes éligibles**, pas au nombre de services du catalogue ; vérifier `NOT_RUN`, `DENIED`, `STALE`, `UNKNOWN` distincts de `DOWN`.
- Vérifier CPU cœurs, RAM MiB, réseau KiB/s, ZFS et TrueNAS Apps uniquement si une source réelle est présente. 0 mesuré est différent de « — ». Aucun débit de conteneur ne prouve une connexion source→destination.
- Contrôler une ouverture froide, une session expirée, une révocation OWNER et le SHA/image réelle. Les tableaux privés ne persistent jamais côté stockage public.

## Tests locaux sans LAN

```bash
node --check nabla/api/assets/home-operations.js
node --test tests/js/home-operations-model.test.mjs tests/js/home-operations-warmup.test.mjs tests/js/home-public-cache.test.mjs
python -m pytest -q tests/unit/test_home_operations_contract.py tests/unit/test_ui_public_services.py
```

**Autres preuves ciblées** : [couverture et provenance](cloud-probe-evidence-coverage.md), [OWNER Cloud/TrueNAS](fastapi-truenas-owner-acceptance-20261029.md), [Prometheus et accès](fastapi-observability-acceptance.md). Le runtime est `NOT_RUN` tant qu'une session autorisée ne l'a pas réellement observé.
