## ADDED Requirements

### Requirement: Orchestration Strix, benchmark et normalisation SARIF

Le système SHALL respecter le contrat DAST-01/04/05 : Réutiliser le pipeline H13 et le harness AISEC; comparer GPT-4.1, GPT-4.1-mini, GLM-5.3 distant, Bonsai et Qwen local sur fixtures isolées. Mesurer précision, rappel, coût, durée et appels outils. Vérifier la disponibilité réelle des modèles et le format natif avant adaptation SARIF 2.1.0; réimport DefectDojo idempotent.

#### Scenario: Préparation et réception contrôlées

- **WHEN** une exécution est demandée
- **THEN** les prérequis, le périmètre autorisé et les limites sont vérifiés avant activation
- **AND** les preuves sont conservées sans données sensibles

#### Scenario: Prérequis absent

- **WHEN** une autorisation ou une preuve d'isolation manque
- **THEN** l'exécution est refusée et le statut reste NOT_RUN ou DENIED sans résultat inventé.
