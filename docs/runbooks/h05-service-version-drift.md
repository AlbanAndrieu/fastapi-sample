# H17/H05 — Versions des services, LTS et Renovate (OWNER)

> CODED dans cette PR ; DEPLOYED/ACCEPTED : NOT_RUN. Aucun changement de TrueNAS, clé, image, règle d'accès ou service.

## Contrat et interface

Après déverrouillage OWNER de `/api?operator=1&ui_full=1`, le panneau « 📦 Versions » lit `GET /api/homelab/versions`.
Les lignes sont rattachées à `entityRef` et à la liaison `x-nabla.runtime` de l'artefact Backstage V2, vérifié avec `catalogRevision`.

- Catalogue : `match` / `drift` / `stale` / `unknown`, comparaison de l'image déclarée et de l'image réelle de `app.query`. Un tag sans digest résolu ne prouve pas l'égalité d'un digest.
- LTS : `current` / `behind` / `different` / `not_applicable` / `stale` / `unknown`. API endoflife.date v1, uniquement avec un produit explicitement déclaré et une branche signalée `isLts`; une version récente n'est pas nécessairement LTS.
- Renovate : `pending` uniquement si un bot Renovate possède une PR ouverte avec modification d'image correspondant au bon fichier Compose et au dépôt de l'image. Sans preuve / sur échec réseau, `unknown`, jamais `none` inventé. Le résultat `none` exige aussi un dernier run Renovate sur master récent (8 jours maximum), dont les étapes de contrôle des credentials App, de création du token et d'exécution Renovate ont effectivement réussi. `renovateScanState` expose la preuve de workflow (`success`, `failed`, `skipped`, `stale`, `not_run`, `unknown`). Ce succès ne démontre ni couverture de toutes les dépendances ni absence d'upgrade : les limites et approbations Renovate peuvent différer les PR. Une PR confirmée reste `pending` même si le dernier scan échoue.
- Les compteurs `catalogUnknown`, `ltsUnknown`, `renovateUnknown` sont visibles et ne contribuent pas à une conformité présumée.
- `catalogLtsState` compare la version déclarée à la même cible LTS ; `ltsUpgradeAction` distingue `catalog_update_review`, `deployment_update_review`, `branch_review`, `unknown`, `not_applicable` et `none`. `ltsMissingUpgrades` compte uniquement les deux premières actions ; une PR Renovate liée au dépôt d'image ne prouve pas qu'elle atteint la cible LTS. `branch_review` n'autorise aucun downgrade. Les recommandations ne mutent rien.

## Support logiciel indépendant de LTS

Le même résultat endoflife.date alimente `catalogSupportState` et
`runtimeSupportState` (`maintained`, `eol`, `unknown`, `stale`).
Une branche non-LTS peut rester maintenue. `ltsPolicyState` sépare
`maintained_lts`, `no_maintained_lts`, `no_lts_listed` et `unknown`.
Un résultat sans LTS listée ne constitue pas une attestation exhaustive
de politique éditeur. Les cycles numériques sont comparés uniquement
aux tags complets, sur correspondance unique et dans les bornes du
dernier patch publié. Les tags suffixés, versions non observées, sources
de plus de 48 heures ou dates incohérentes ne sont pas déclarés conformes.
`lifecycleGeneratedAt` expose la date de génération du fournisseur.
Aucune requête supplémentaire ni recommandation automatique de downgrade.

## Blocage producteur à traiter dans nabla-compose

Le catalogue courant `catalog/generated/entities.json` dispose des liaisons et chemins `x-nabla.runtime.source`, mais **la couverture des tags d'images et du mapping produit LTS doit être reçue**. Les lignes sans politique ou observation restent unknown. Le périmètre actuel est TrueNAS Apps ; Kubernetes/VM/multi-images non liés restent à compléter côté producteur, sans présumer la couverture de tous les services.
Le générateur `scripts/nabla_ops/catalog_exports.py` enrichit désormais les liaisons Compose (PR Compose #598 fusionnée). Au relevé Git du 14/12 : 238 entités, 154 liaisons TrueNAS, 143 images et 7 politiques produit. Les 11 autres liaisons et 147 politiques restent à couvrir sur preuves ; déploiement et recette OWNER de cette révision NOT_RUN dans cette passe.
Les images contenant des variables sans valeur par défaut, des tags flottants et des digests non comparables doivent rester `unknown`.
Ne jamais éditer manuellement le cache froid `fastapi-sample/nabla/api/data/catalog-snapshot.json` ni créer un inventaire concurrent.
Regénérer les artefacts canoniques, leur SHA-256 et les tests de convergence sur le dépôt producteur avant de déclarer la réception.

## Données, sécurité et coût

- Route classée `OWNER` par `nabla/route_policy.py`, pas dans le DTO anonyme `/api/ui/services`.
- GitHub fixé au dépôt public `AlbanAndrieu/nabla-compose`, lecture des PR bot et du dernier run du workflow Renovate (REST Actions, tentative exacte, sans lecture des logs) ; pagination/fichiers incomplets = `unknown`.
- endoflife.date fixé à `https://endoflife.date/api/v1/products/` avec slug explicitement validé.
- Sources réseau facultatives, timeout 3 s, cache 15 min ; aucune mise à niveau ou opération sur le LAN.
- `HOMELAB_VERSION_GITHUB_READ_TOKEN` optionnel : jeton strictement lecture seule (Pull requests et Actions: read si nécessaire), sans rôle Renovate d'écriture. Le dépôt Compose utilise désormais une GitHub App Renovate dédiée ; ne pas réutiliser sa clé privée dans FastAPI.
- Une PR Renovate n'est pas un déploiement. La version d'App TrueNAS n'est pas la version de son image.

## Commandes de recette sur un vrai checkout

```bash
uv run --no-sync pytest -q tests/unit/test_service_version_drift.py tests/unit/test_service_version_ui.py
uv run --no-sync pytest -q tests/unit/test_homelab_runtime.py
bash scripts/agent-quality-gate.sh --fix
```

Puis vérifier en environnement OWNER autorisé la révision, l'heure `observedAt`, les images et les refus HTTP 401/403.
Conserver les preuves runtime hors Git. L2/L3, déploiement, et réception des métadonnées producteur : NOT_RUN.
