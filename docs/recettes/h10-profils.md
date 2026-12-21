# Réception H10 — profils TrueNAS

## Item

H10 / RUN-01. Les tâches détaillées restent dans [OpenSpec](../../openspec/changes/accept-truenas-profiles-h10/tasks.md). Aperçu FastAPI en lecture seule : 5 tests et 24 sous-tests PASS le 21/12/2026, sans recette TrueNAS.

## Préconditions

Propriétaire Compose sur Workstation autorisée ; inventaire Apps/VM/crons/ZFS, capacité, dépendances, images réelles et session OWNER. Lire la [transition opérateur](../runbooks/home-operations-transition.md). Aucune activation ni redémarrage implicite.

## Commandes

Vérification hors ligne depuis FastAPI :

```bash
bash scripts/run-pytest-compact.sh tests/unit/test_homelab_profile_preview.py
```

Pour la réception hôte, employer les commandes TP-06/TP-07 revues du checkout Compose et ses interfaces TrueNAS autorisées, pas une nouvelle commande apply FastAPI. L'opérateur recueille inventaire, appId Gatus et rendu OWNER avant toute décision de reprise. Redémarrage, upgrade et rollback exigent son autorisation séparée.

## Critères d'acceptation

App volontairement arrêtée toujours inactive après reboot, upgrade et rollback ; Running True/False/Unknown fidèle ; appId exact, jamais rapprochement au titre. Conserver date UTC, SHA/image, révisions, résultat attendu/réel et preuve UI OWNER. Les drapeaux apply ou sécurité forgés restent refusés.

## Reçu

NOT_RUN : ni accès TrueNAS ni identité OWNER de réception sur la devbox. Responsable propriétaire Compose ; déclencheur : inventaire réel et fenêtre de recette autorisée. Trace H10 / PR #603. H16/H04 restent conditionnés à cette réception.
