# Tâches — Restitution des preuves privées du Deception Lab

## 1. Résidus à réceptionner

- [x] 1.1 [CODE] [TP-08] Conserver DTO/preview déjà codé ; intégrer reçus d'isolation/ressource/rollback provenant de Compose, sans mutateur de profil ; tests de révision/fraîcheur/absent/invalide (contrat consommateur v1 `ProfileReceipt` dans `nabla/api/homelab_profile_preview.py`, à aligner sur le producteur Compose ; réception runtime NOT_RUN).
- [ ] 1.2 [CODE] [HP-07] Implémenter validation/ACL OWNER de la projection d'événements agrégés, tests de refus 401/403 et rejet d'un payload brut ; jointure entityRef/catalogRevision.
- [ ] 1.3 [HP-07/TP-08] Réutiliser UI OWNER existante pour profils/états/raisons d'arrêt et mesures du lab, sans nouveaux endpoints publics ; recette indépendante après déploiement autorisé.

Les gates et reçus historiques restent dans la roadmap ; ne cocher qu'avec preuve au périmètre de la tâche. Aucune activation implicite.
