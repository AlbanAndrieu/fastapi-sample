# Tâches — Restitution des preuves privées du Deception Lab

## 1. Résidus à réceptionner

- [ ] 1.1 [TP-08] Conserver DTO/preview déjà codé ; intégrer reçus d'isolation/ressource/rollback provenant de Compose, sans mutateur de profil ; tests de révision/fraîcheur/absent/invalide. **BLOCKED (23/12)** : Compose ne publie encore aucun contrat de reçu (complete-deception-profile 1.2/1.5/1.7) ; ne pas l'inventer côté FastAPI. Rétablir `[CODE]` quand le schéma versionné existe.
- [ ] 1.2 [HP-07] Implémenter validation/ACL OWNER de la projection d'événements agrégés, tests de refus 401/403 et rejet d'un payload brut ; jointure entityRef/catalogRevision. **BLOCKED (23/12)** : attend le contrat d'événements expurgés de Compose (complete-deception-components 1.3). Rétablir `[CODE]` ensuite.
- [ ] 1.3 [HP-07/TP-08] Réutiliser UI OWNER existante pour profils/états/raisons d'arrêt et mesures du lab, sans nouveaux endpoints publics ; recette indépendante après déploiement autorisé.

Les gates et reçus historiques restent dans la roadmap ; ne cocher qu'avec preuve au périmètre de la tâche. Aucune activation implicite.
