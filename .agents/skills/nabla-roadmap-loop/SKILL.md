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
python3 scripts/agent-pass-triage.py start --lane delivery  # ou maintenance pour CI
python3 scripts/agent-pass-triage.py check --gate l1   # puis l2, l3
python3 scripts/agent-pass-triage.py report
```

- Un seul `ITEM` par passe ; suivre ses `COMMANDE=` exactes. `auto` conserve la priorité CI ; le scheduler doit réserver une passe `delivery` indépendante de `maintenance`. Sur PR Ready : lecture seule, prochaine tâche indépendante si CI verte ou passe de livraison dédiée ; ne pas toucher à la PR en revue. Ne jamais annuler Ready automatiquement. Une tâche OpenSpec
  `[CODE]` libre (même indentée) est prioritaire. Les recettes H05/H17 et autres
  `RUNTIME_WAIT`/`[OWNER]` restent NOT_RUN : aucun SSH/LAN, aucune question,
  aucun ordre d'exécution au propriétaire. Sans tâche libre, `IMPROVEMENT` exige
  un défaut reproductible ou une mesure ; sinon aucun changement ni PR cosmétique.
- `start` réserve la tâche qu'il donne (fichier partagé entre clones, 6 h).
  Avant de modifier une PR : `python3 scripts/agent-pass-triage.py claim --key <n° PR>`
  (code 3 = réservée ailleurs, la sauter), `release --key …` après publication.
- Budget 1 440 s par défaut (`--budget-seconds`) ; réserver les 240 dernières secondes aux gates et au rapport, ne pas lancer de nouvelle tâche. `PASS_RECEIPT` sépare maintenance et livraison ; seules la tâche fermée, le diff code/test et L1 exacte comptent comme livrable local, jamais comme réception runtime.
- Sortie des portes dans un journal de `~/w/fastapi-sample-ops/logs/`, lire
  seulement la fin ; `gh` toujours avec `--json … --jq`.

## Moteur commun (pilote)

Cible : le moteur de nabla-openclaw avec l'extension `fastapi-roadmap-v1`,
même `--root` et même `--plugin` à chaque appel :

```bash
pass-triage start --root "$(git rev-parse --show-toplevel)" --plugin fastapi-roadmap-v1
```

L'orchestrateur canonique doit encore transmettre les deux files et enlever l'attente globale sur Ready sans toucher aux PR en revue. Cette PR FastAPI n'installe ni le scheduler ni le moteur commun. Garder le CLI natif tant que la recette PT-01 (passes réelles, bascule) n'est
pas reçue : [recette](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/docs/recettes/pt-01.md).

## Réécrire la branche de la passe

Accord permanent du propriétaire (24/12/2026) : regrouper ou réécrire les
commits de sa propre branche de PR et la pousser en force ne demande plus de
confirmation, par exemple pour retirer une valeur factice signalée par
GitGuardian. Conditions, toutes requises :

- branche de travail de la passe, sans commit d'un autre auteur ; jamais
  `master` ni la branche d'un autre agent ;
- `git push --force-with-lease=<branche>:<SHA distant attendu>`, jamais
  `--force` seul ; en cas de refus, s'arrêter et relire la branche ;
- même contenu final avant et après un simple regroupement (`git diff` vide) ;
- un vrai secret n'est pas réglé par la réécriture : le signaler au
  propriétaire, qui décide de sa rotation.

Dans un test, utiliser un témoin en clair (`private marker 0`), jamais une
valeur qui ressemble à un secret.

## Limites

Jamais de fusion, de Ready, de déploiement FastAPI Cloud ou TrueNAS, de
contournement de hook ni d'affichage de secret. `DEPLOYED` et `ACCEPTED`
restent `NOT_RUN` sans réception connectée.
