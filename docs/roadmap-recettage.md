# File de recettage FastAPI

Les tests locaux ne valent ni déploiement ni acceptation. Cette file référence les fiches exécutables, sans dupliquer les tâches OpenSpec.

| Item | Fiche | État et déclencheur | Responsable |
| --- | --- | --- | --- |
| H17 / F11 | [Catalogue V2 inter-dépôts](recettes/h17-v2.md) (`docs/recettes/h17-v2.md`) | NOT_RUN : identité OWNER/SERVICE et preuves du déploiement commun absentes ; reprendre depuis la Workstation authentifiée. | Propriétaire, mainteneurs Compose/Site |
| H13 / DAST-01/04/05 | [Résumé privé Strix](recettes/h13-strix.md) (`docs/recettes/h13-strix.md`) | NOT_RUN : artefacts privés et réception DAST-02/03 absents de la devbox ; exécuter après réception du worker et du modèle. Trace : PR #603, H13 de la roadmap. | Propriétaire FastAPI / Workstation |
| H10 / RUN-01 | [Profils TrueNAS](recettes/h10-profils.md) (`docs/recettes/h10-profils.md`) | NOT_RUN : accès hôte/OWNER absent ; reprise en fenêtre autorisée après inventaire. | Propriétaire Compose |
| H16 | [Identité et ESO](recettes/h16-identite.md) (`docs/recettes/h16-identite.md`) | NOT_RUN : H10 et accès Keycloak/ESO manquants ; reprise après H10. | Propriétaire Compose/FastAPI |
| H04 | [Isolation du lab](recettes/h04-isolation.md) (`docs/recettes/h04-isolation.md`) | BLOCKED / NOT_RUN : H10/H16 et confinement non reçus ; simulation après autorisation. | Propriétaire Compose/OWNER |
