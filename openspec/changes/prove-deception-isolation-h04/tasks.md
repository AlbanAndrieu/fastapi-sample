# Tâches — Isolation du Deception Lab — H04

## 1. Résidus à réceptionner

- [ ] 1.1 Recevoir H10, TP-06/TP-07 et confinement egress deny-all de Compose, sans activation automatique.
- [ ] 1.2 Exécuter les douze scénarios HP bénins, joindre les reçus SHA/image et le rollback.
- [ ] 1.3 Relier les preuves à add-mcp-deception-controls et add-deception-evidence-projection, sans réimplémenter leurs tâches.
- [ ] 1.4 Contrôler l'absence d'accès secrets/datasets, la séparation MCP et la stabilité WAF avant accord OWNER.

## 2. Validation et clôture

- [x] 2.1 Valider ce changement avec `openspec validate prove-deception-isolation-h04 --strict` (CLI épinglé dans `openspec/tooling`). Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.
