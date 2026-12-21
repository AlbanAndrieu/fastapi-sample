# Conception

## Context

Ordre global inchangé : H17 → H05 → H13 → H10 → H16 → H04 → H19 → H18. Préparation hors ligne possible; aucune activation sans autorisation et preuve d'isolation. ZAP/Nuclei restent les références. Cibles synthétiques explicitement autorisées uniquement. Aucun secret réel, accès aux données privées ou exposition WAN. Statuts CODED/TESTED/DEPLOYED/ACCEPTED distincts.

## Goals / Non-Goals

Réutiliser le pipeline H13 et le harness AISEC; comparer GPT-4.1, GPT-4.1-mini, GLM-5.3 distant, Bonsai et Qwen local sur fixtures isolées. Mesurer précision, rappel, coût, durée et appels outils. Vérifier la disponibilité réelle des modèles et le format natif avant adaptation SARIF 2.1.0; réimport DefectDojo idempotent.

## Decisions

Contrat FastAPI commun; infrastructure Compose; worker workstation; projection privée Site. Réutiliser les contrôles AISEC et H13 existants. Échec fermé, limites de ressources et arrêt opérateur. Les preuves portent SHA, date UTC, environnement, scope, résultat et rollback.

## Risks / Trade-offs

Coût, faux positifs, capacité GPU et disponibilité des modèles à mesurer. Aucun résultat supposé.

## Contrat Strix (21/12/2026)

Le CLI Strix OSS 1.8.1 produit nativement `findings.sarif` (SARIF 2.1.0) et `run.json`. Le modèle principal est l'alias LiteLLM privé `pentest` fourni par nabla-compose, mappé à gpt-5.6 Workstation (disponibilité à confirmer). Le worker reste hors FastAPI ; jamais de lancement de scan ou accès Docker depuis une route HTTP ou MCP. Ne pas changer le pilote AISEC `uncensored`. Le script local `scripts/security/strix_report.py` accepte seulement des fichiers privés et des runs terminés avec preuve de complétude SARIF. Le résumé expurgé expose uniquement compteurs et empreintes de deux artefacts. Aucune publication ou import automatique, aucune clôture sur résultat vide ou incomplet. Vérification du scope, du modèle et de la réception indépendante avant tout import. Conserver ZAP/Nuclei.
