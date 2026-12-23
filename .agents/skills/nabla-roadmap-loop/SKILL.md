---
name: nabla-roadmap-loop
description: >-
  Adaptateur fastapi-sample du skill de passe canonique (nabla-openclaw
  nabla-roadmap-pass) : triage, réservations, portes L1/L2/L3 et rapport propres
  à ce dépôt. À lire pour toute passe roadmap lancée depuis fastapi-sample.
---
# Passe roadmap — adaptateur fastapi-sample

Le comportement commun (aucune question, décisions contestées, défauts,
`RUNTIME_WAIT`, publication, compte rendu) est le skill canonique
[`nabla-roadmap-pass`](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/workspaces/coder/skills/nabla-roadmap-pass/SKILL.md)
de nabla-openclaw. `AGENTS.md` reste prioritaire. Ce fichier ne garde que ce
qui est propre à ce dépôt ; ne pas suivre l'adaptateur de nabla-compose
(options `--repo-root`/`--run-id` inconnues ici).

## Triage

Depuis la racine d'un clone propre, sur `origin/master` à jour :

```bash
python3 scripts/agent-pass-triage.py start
python3 scripts/agent-pass-triage.py check --gate l1   # puis l2, l3
python3 scripts/agent-pass-triage.py report
```

- Un seul `ITEM` par passe ; suivre ses `COMMANDE=` exactes. Une tâche OpenSpec
  `[CODE]` libre passe avant les recettes H05/H17.
- `start` réserve la tâche qu'il donne (fichier partagé entre clones, 6 h).
  Avant de modifier une PR : `python3 scripts/agent-pass-triage.py claim --key <n° PR>`
  (code 3 = réservée ailleurs, la sauter), `release --key …` après publication.
- Sortie des portes dans un journal de `~/w/fastapi-sample-ops/logs/`, lire
  seulement la fin ; `gh` toujours avec `--json … --jq`.

## Moteur commun (pilote)

Cible : le moteur de nabla-openclaw avec l'extension `fastapi-roadmap-v1`,
même `--root` et même `--plugin` à chaque appel :

```bash
pass-triage start --root "$(git rev-parse --show-toplevel)" --plugin fastapi-roadmap-v1
```

Garder le CLI natif tant que la recette PT-01 (passes réelles, bascule) n'est
pas reçue : [recette](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/docs/recettes/pt-01.md).

## Limites

Jamais de fusion, de Ready, de déploiement FastAPI Cloud ou TrueNAS, de
contournement de hook ni d'affichage de secret. `DEPLOYED` et `ACCEPTED`
restent `NOT_RUN` sans réception connectée.
