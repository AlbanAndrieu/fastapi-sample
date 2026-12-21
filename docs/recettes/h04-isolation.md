# Réception H04 — isolation du Deception Lab

## Item

H04 reste BLOCKED. Cette fiche suit [prove-deception-isolation-h04](../../openspec/changes/prove-deception-isolation-h04/tasks.md) ; elle ne clôt pas les tâches de projection HP-07/TP-08 ni AISEC.

## Préconditions

H10 et H16 reçus, confinement Compose validé, fixtures synthétiques et fenêtre de simulation expressément autorisée par le propriétaire. Aucune cible tierce, donnée privée, exposition WAN ou activation implicite.

## Commandes

Vérifier le refus du profil et des drapeaux forgés dans le contrat existant :

```bash
bash scripts/run-pytest-compact.sh tests/unit/test_homelab_profile_preview.py
```

Après réception des préconditions, exécuter depuis la Workstation les scénarios HP-01 à HP-12 de la procédure Compose revue. Ne pas inventer de commande de lancement ici : le profil et les cibles doivent être ceux autorisés par le propriétaire. Reporter un reçu distinct par scénario.

## Critères d'acceptation

Egress deny-all, absence d'accès secrets/datasets/identités, MCP sans scope refusé indépendamment du modèle, stabilité WAF, preuves SHA/image/UTC et rollback. Tous les HP portent PASS/FAIL/NOT_RUN ; scénario absent implique BLOCKED. Les tests Python ne prouvent pas le confinement.

## Reçu

NOT_RUN : H10/H16 et confinement hôte non reçus, aucun accès de simulation autorisé sur la devbox. Responsable propriétaire Compose/OWNER ; déclencheur réception H10/H16 et autorisation de simulation. Trace H04 / PR #603. Les tâches de projection restent ouvertes dans leurs OpenSpec, sans les déclarer livrées par cette fiche.
