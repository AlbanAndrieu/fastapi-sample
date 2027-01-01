---
name: nabla-roadmap-loop
description: >-
  Adaptateur FastAPI du skill canonique nabla-openclaw pour les passes roadmap.
  Charger uniquement pour une passe autonome sur ce dépôt.
---
# Passe roadmap — adaptateur FastAPI

Le [skill canonique nabla-roadmap-pass](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/workspaces/coder/skills/nabla-roadmap-pass/SKILL.md)
porte le protocole commun (files, sélection, budget, réservations, publication et
reçus). Ne pas le recopier. `AGENTS.md` porte la politique du dépôt ; le
[playbook](../../../docs/agent-execution-playbook.md) porte les exceptions et
les contrôles locaux. Charger seulement les sections utiles.

## Compatibilité locale jusqu'à réception PT-01

Depuis la racine du worktree FastAPI :

```bash
python3 scripts/agent-pass-triage.py start --lane delivery  # ou maintenance
python3 scripts/agent-pass-triage.py check --gate l1        # puis l2/l3 selon COMMANDE
python3 scripts/agent-pass-triage.py report
```

Suivre l'ITEM et les commandes émises, y compris les reprises EN_COURS et les
réservations `claim --key <n° PR>` / `release --key <n° PR>`. Les tâches OpenSpec
`[CODE]` libres remplacent les fiches de recette : ni SSH/LAN, ni demande au
propriétaire ; les réceptions restent NOT_RUN. Ne pas muter une Ready, ni
déclarer une livraison sur un simple correctif de CI. Les portes et le reçu
restent sous contrôle du CLI natif ; ne pas lui substituer une réussite supposée.

## Pilote canonique (lecture seule)

```bash
python3 scripts/agent-pass-triage.py route --lane delivery
```

Ce transport épingle le SHA OpenClaw et n'active ni modèle ni publication.
L'extension est `fastapi-roadmap-v1` ; conserver le CLI natif jusqu'à la
[recette PT-01](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/docs/recettes/pt-01.md).
FastAPI ne doit pas installer ou activer OpenClaw.

Pour une réécriture de sa propre branche autorisée le 24/12/2026, appliquer
la politique de coordination PR dans AGENTS.md et le playbook : lease au SHA
distant exact, aucun commit tiers, aucun contournement de gate, aucune fusion.
Un vrai secret nécessite une rotation décidée par le propriétaire ; un test
utilise un témoin en clair, jamais une valeur ressemblant à un secret.
