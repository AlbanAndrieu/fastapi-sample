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

### Requirement: Lecture privée du SARIF natif Strix

FastAPI SHALL préparer un résumé de réception hors ligne du run Strix terminé et de son SARIF 2.1.0 natif sans transmettre les messages, chemins de cibles ni preuves sensibles.

#### Scenario: Résumé d'un rapport complet

- **WHEN** les deux fichiers privés sont présents et le run et les invocations sont complets
- **THEN** le résumé fournit les compteurs par sévérité et les empreintes des fichiers pour revue
- **AND** les résultats de couverture ne comptent pas comme des vulnérabilités.

#### Scenario: Run interrompu ou preuve manquante

- **WHEN** le run n'est pas terminé, le format est incorrect ou la preuve de complétude manque
- **THEN** le résumé est refusé et aucun import ni fermeture de finding n'a lieu.

### Requirement: Export DAST privé et minimal

Le collecteur SHALL conserver le SARIF natif comme preuve privée, et produire uniquement après revue un export Generic Findings Import non vérifié, dynamique, sans texte ou emplacement d'origine.

#### Scenario: Empreintes revues et run complet

- **WHEN** les deux SHA-256 approuvés correspondent aux preuves privées complètes, avec des identités de findings valides et distinctes
- **THEN** l'export contient uniquement les champs du contrat DAST minimal et une empreinte de transfert
- **AND** aucun fichier existant n'est écrasé

#### Scenario: Preuve invalide ou vide

- **WHEN** une empreinte est différente, un run est incomplet, un finding est sans identité ou en doublon, ou aucun finding n'est éligible
- **THEN** aucun export importable n'est créé et aucune fermeture de finding n'est autorisée
