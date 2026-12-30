# Tâches — DAST-01/04/05

## 1. Préparation

- [ ] Réconcilier les tâches existantes H13/H04/AISEC/W15 applicables sans rejouer les acquis.
- [ ] 1.2 Réutiliser le pipeline H13 et le harness AISEC; comparer GPT-4.1, GPT-4.1-mini, GLM-5.3 distant, Bonsai et Qwen local sur fixtures isolées. Mesurer précision, rappel, coût, durée et appels outils. Vérifier la disponibilité réelle des modèles et le format natif avant adaptation SARIF 2.1.0; réimport DefectDojo idempotent.
  - [ ] 1.2a [CODE] Préparer le calcul de précision/rappel DAST sur des résultats SARIF Strix et un attendu synthétiques, réutiliser le lecteur natif et la couche de métriques AISEC sans deuxième runner. Cas négatifs : résultat incomplet/dupliqué, couverture inconnue, métriques manquantes ne doivent jamais produire un verdict PASS ni un coût nul inventé. Tests hermétiques, aucun scan ni appel modèle. Les mesures réelles et l'import restent en 1.2/2.
- [ ] Valider les contrats hors ligne et les tests négatifs.

- [x] Vérifier le format Strix natif et créer le résumé privé de réception avec tests négatifs.
- [x] Coder un export DAST minimal privé à partir du SARIF natif revu (double SHA-256, identité stable, refus des rapports incomplets/vides/doublons).
- [ ] Recevoir le worker isolé DAST-02 et l'alias pentest/gpt-5.6 DAST-03, vérifier scope et modèle réels. Valider le réimport privé DefectDojo (Generic Findings Import dérivé du SARIF natif) (idempotence, aucun effacement sur run incomplet) avant branchement UI.

## 2. Réception

- [ ] Vérifier les prérequis inter-dépôts et obtenir l'autorisation opérateur avant toute exécution connectée.
- [ ] Produire les preuves datées et vérifier le rollback.

État runtime : NOT_RUN.

Le [contrat commun des profils DAST](../add-dast-scan-profiles/tasks.md) définit
le scope synthétique interne pour DAST-02 ; aucun scan agentique externe autorisé.
