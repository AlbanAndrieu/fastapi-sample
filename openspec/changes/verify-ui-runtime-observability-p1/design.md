# Conception — UI OWNER, reprise et observabilité — RUN-01/F01/F06/F02/F08/H14/F07

## Responsabilités et dépendances

FastAPI détient l'UI et la projection ; Compose détient Prometheus, hôtes et métriques ZFS.

Accès navigateur OWNER Keycloak et vues publiques Cloud/TrueNAS autorisées.

## Décisions

1. Tester les vues froide, chaude, retour après veille, perte réseau et revalidation sur téléphone sans fuite OWNER.
2. Comparer métriques Redis, CPU, RAM, ZFS, hôte et service en conservant la provenance et le coût ; interpréter séparément les phases de démarrage.

## Sécurité et non-objectifs

Une métrique absente n'est pas zéro ; un timeout ou une sonde interdite n'est ni DOWN ni OK. Aucun probe Cloud→LAN.

Les tâches ne remplacent pas la preuve CODED/TESTED/DEPLOYED/ACCEPTED par SHA, image, environnement, date, refus et rollback.

## Retour arrière

Conserver les anciennes routes et outils jusqu'à réception indépendante, puis désactiver uniquement le nouveau comportement après décision OWNER. Aucun déploiement implicite.
