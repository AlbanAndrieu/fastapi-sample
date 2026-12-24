# Tâches — HAOS puis inventaire IoT — H19/H18

## 1. Résidus à réceptionner

- [ ] 1.1 Recetter sauvegarde neuve restaurée, OS/Core/Supervisor, reboot et rollback HAOS.
- [ ] 1.2 Vérifier l'App TrueNAS legacy STOPPED après reprise sans réinstaller HAOS.
- [ ] 1.3 Après H19, consolider les IDs NetBox/Scanopy/ntopng et relations hôte→service→appareil.
- [ ] 1.4 Recetter Flexom/Overkiz avant les pilotes USB/radio sans action volets/alarme.

## 2. Validation et clôture

- [x] 2.1 Valider ce changement avec `openspec validate verify-haos-iot-h19-h18 --strict` (CLI épinglé dans `openspec/tooling`). Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.
