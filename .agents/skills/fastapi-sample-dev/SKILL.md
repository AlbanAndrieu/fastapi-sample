---
name: fastapi-sample-dev
description: >-
  Boucle de développement de fastapi-sample (branche, dépendances, tests du plus
  ciblé au plus large, publication en PR Draft, interdits). À lire avant toute
  tâche de code sur ce dépôt, quel que soit l'exécutant : devbox OpenClaw,
  worker OpenHands ou workstation.
---
# fastapi-sample — boucle de développement

Toutes les commandes se lancent depuis la racine du checkout (cwd explicite).
Ne pas inventer d'autres scripts ou options : en cas de doute, lire `justfile`
et `AGENTS.md`. L'environnement d'exécution (clone, chemins, proxy) relève de
l'enveloppe de l'exécutant, pas de ce skill.

## 1. Contexte

Lire `AGENTS.md`, puis la seule section utile à la tâche :
`just agent-context <ui|api|quality|...>` (ou `auto`) liste chemins, branche et
premier contrôle, sans réseau. Charger ensuite un seul skill de la table de
routage d'`AGENTS.md` (`local-first-quality` décrit les gates L1/L2/L3).

Pour une passe roadmap planifiée ou déléguée, `python3 scripts/agent-pass-triage.py start`
choisit l'item et donne les commandes exactes de branche, gate et rapport ;
les sections 2 et 4 ne servent alors qu'en mode interactif.

## 2. Branche de travail

Reprendre la PR ouverte compatible (`gh pr list --state open`) ; sinon :

```bash
git fetch origin master && git switch -c <type>/<sujet-court> origin/master
```

Jamais de modification ni de commit sur `master`.

## 3. Dépendances et vérifications (du plus ciblé au plus large)

```bash
uv sync --frozen
bash scripts/run-pytest-compact.sh tests/unit/<fichier>.py  # test le plus proche
just test-local-first                                        # L1 rapide, sans réseau
just ui-quick                                                # seulement pour l'UI
just docs-links                                              # seulement pour la doc
just lint && just format-check
just quality                                                 # L2, plusieurs minutes
```

Lancer d'abord le test le plus proche du changement. Suivre `just quality` sans
le relancer en boucle ; relire le diff du formateur. Ne jamais supprimer un
verrou `QG_LOCKED`.

Un outil absent (`trivy`, `betterleaks`…) donne `NOT_RUN` avec sa raison. Dans
un bac à sable sans réseau sortant, une vérification qui télécharge ou appelle
un service externe est `NOT_RUN` avec sa raison, jamais un `PASS`.

## 4. Publier (sur demande explicite du propriétaire)

Une passe planifiée vaut demande : suivre `NEXT_ACTION=PUBLISH_DRAFT` de `report`.

```bash
git add -- <fichiers modifiés> && git diff --cached --stat
git commit -m "<type>(<scope>): <résumé en anglais>"
bash scripts/agent-publish.sh                                # L3 sur le commit propre
git push -u origin HEAD
gh pr create --draft --base master --title "<titre>" --body-file <fichier>
```

- Conventional Commits en anglais, comme l'historique ; aucune directive globale
  de skip CI sur PR, conformément à AGENTS.md. Les gates requises tournent en Draft.
- Indexer uniquement ses propres fichiers : jamais `git add -A`/`.`.
- Corps de PR en français selon le gabarit du skill `pr` de nabla-openclaw
  (`workspaces/coder/skills/pr/SKILL.md`), avec statuts `PASS`/`FAIL`/`NOT_RUN`
  et SHA exact ; la ligne d'attribution est celle de l'exécutant.
- Donner l'URL de la PR et s'arrêter : pas de merge, pas de Ready.

## Interdits

- Contourner un hook ou une gate (`--no-verify`, `SKIP_*`, `core.hooksPath`),
  affaiblir un scan de sécurité, afficher un secret ou un `.env`.
- Déclarer un succès runtime, Cloud ou L3 sans preuve au SHA exact.
- Fusionner, passer Ready, pousser sur `master`, réécrire l'historique sans
  `--force-with-lease` au SHA attendu.

## Échecs fréquents

| Symptôme | Cause | Action |
| --- | --- | --- |
| `403`, `CONNECT tunnel failed`, DNS en échec | réseau sortant filtré | `NOT_RUN` avec la raison, ne pas contourner |
| `remote: Permission denied` sur `.github/workflows` | le jeton n'a pas ce droit, c'est voulu | retirer ce changement |
| `QG_LOCKED` (code 75) | une autre gate tourne sur ce checkout | attendre, ne pas supprimer le verrou |
