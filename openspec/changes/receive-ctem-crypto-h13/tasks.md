# Tâches — Réception CTEM/SAST/DAST et crypto — H13/F10

## 1. Résidus à réceptionner

- [ ] 1.1 Vérifier montages privés RO, UID et droits 0600, puis ACL négatives 401/403/429.
- [ ] 1.2 Exécuter deux cycles SARIF/DefectDojo avec réimport, déduplication et réouverture indépendamment contrôlés.
- [ ] 1.3 Recetter ZAP 10023/40018, Nuclei, Trivy, Prowler et les sondes SSH/TLS/PQC par environnement sur SHA réel.
- [ ] 1.4 Conserver le rollback et les refus sans dégrader les contrôles de sécurité.

## 2. Validation et clôture

- [ ] 2.1 Valider ce changement avec `openspec validate receive-ctem-crypto-h13 --strict` (CLI épinglé dans `openspec/tooling`).
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.
