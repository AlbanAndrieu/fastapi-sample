# H17/H05 — Versions des services, LTS et Renovate (OWNER)

> CODED dans cette PR ; DEPLOYED/ACCEPTED : NOT_RUN. Aucun changement de TrueNAS, clé, image, règle d'accès ou service.

## Contrat et interface

Après déverrouillage OWNER de `/api?operator=1&ui_full=1`, le panneau « 📦 Versions » lit `GET /api/homelab/versions`.
Les lignes sont rattachées à `entityRef` et à la liaison `x-nabla.runtime` de l'artefact Backstage V2, vérifié avec `catalogRevision`.

- Catalogue : `match` / `drift` / `stale` / `unknown`, comparaison de l'image déclarée et de l'image réelle de `app.query`. Un tag sans digest résolu ne prouve pas l'égalité d'un digest.
- LTS : `current` / `behind` / `different` / `not_applicable` / `stale` / `unknown`. API endoflife.date v1, uniquement avec un produit explicitement déclaré et une branche signalée `isLts`; une version récente n'est pas nécessairement LTS.
- Renovate : `pending` uniquement si un bot Renovate possède une PR ouverte avec modification d'image correspondant au bon fichier Compose et au dépôt de l'image. Sans preuve / sur échec réseau, `unknown`, jamais `none` inventé.
- Les compteurs `catalogUnknown`, `ltsUnknown`, `renovateUnknown` sont visibles et ne contribuent pas à une conformité présumée.
- `catalogLtsState` compare la version déclarée à la même cible LTS ; `ltsUpgradeAction` distingue `catalog_update_review`, `deployment_update_review`, `branch_review`, `unknown`, `not_applicable` et `none`. `ltsMissingUpgrades` compte uniquement les deux premières actions ; une PR Renovate liée au dépôt d'image ne prouve pas qu'elle atteint la cible LTS. `branch_review` n'autorise aucun downgrade. Les recommandations ne mutent rien.

## Blocage producteur à traiter dans nabla-compose

Le catalogue courant `catalog/generated/entities.json` dispose des liaisons et chemins `x-nabla.runtime.source`, mais **la couverture des tags d'images et du mapping produit LTS doit être reçue**. Les lignes sans politique ou observation restent unknown. Le périmètre actuel est TrueNAS Apps ; Kubernetes/VM/multi-images non liés restent à compléter côté producteur, sans présumer la couverture de tous les services.
Le générateur `scripts/nabla_ops/catalog_exports.py` doit enrichir chaque entité en `x-nabla.runtime.image` (depuis le vrai `image:` Compose) et, lorsqu'une politique éditeur est vérifiée, `x-nabla.releasePolicy.ltsProduct` (slug endoflife.date).
Les images contenant des variables sans valeur par défaut, des tags flottants et des digests non comparables doivent rester `unknown`.
Ne jamais éditer manuellement le cache froid `fastapi-sample/nabla/api/data/catalog-snapshot.json` ni créer un inventaire concurrent.
Regénérer les artefacts canoniques, leur SHA-256 et les tests de convergence sur le dépôt producteur avant de déclarer la réception.

## Données, sécurité et coût

- Route classée `OWNER` par `nabla/route_policy.py`, pas dans le DTO anonyme `/api/ui/services`.
- GitHub fixé au dépôt public `AlbanAndrieu/nabla-compose`, lecture des PR bot seulement ; pagination/fichiers incomplets = `unknown`.
- endoflife.date fixé à `https://endoflife.date/api/v1/products/` avec slug explicitement validé.
- Sources réseau facultatives, timeout 3 s, cache 15 min ; aucune mise à niveau ou opération sur le LAN.
- `HOMELAB_VERSION_GITHUB_READ_TOKEN` optionnel : jeton strictement lecture seule, sans rôle Renovate d'écriture.
- Une PR Renovate n'est pas un déploiement. La version d'App TrueNAS n'est pas la version de son image.

## Commandes de recette sur un vrai checkout

```bash
uv run --no-sync pytest -q tests/unit/test_service_version_drift.py tests/unit/test_service_version_ui.py
uv run --no-sync pytest -q tests/unit/test_homelab_runtime.py
bash scripts/agent-quality-gate.sh --fix
```

Puis vérifier en environnement OWNER autorisé la révision, l'heure `observedAt`, les images et les refus HTTP 401/403.
Conserver les preuves runtime hors Git. L2/L3, déploiement, et réception des métadonnées producteur : NOT_RUN.
