# Mutualisation open source — AISEC-02/03

## Motifs et décisions

| But | Brique libre éprouvée | Décision |
| --- | --- | --- |
| Transport JSON HTTP borné, sans proxy ni redirection | [HTTPX (BSD-3-Clause)](https://github.com/encode/httpx) | Déjà dans pyproject ; adaptateur commun des CLI LiteLLM et Langfuse. Pas de nouveau daemon. |
| Authentification et quotas des modèles | [LiteLLM](https://github.com/BerriAI/litellm) | Conserver le gateway et son contrat ; ne pas réimplémenter le contrôle de dépenses. Vérifier les fonctions et la licence de l'édition installée avant extension. |
| Suites d'évaluation et assertions | [Promptfoo](https://github.com/promptfoo/promptfoo), [pytest (MIT)](https://github.com/pytest-dev/pytest) | Garder les suites existantes et les tests déterministes ; ne pas créer un moteur d'évaluation parallèle. |
| Traces, métriques, scores et alertes | [OpenTelemetry](https://github.com/open-telemetry/opentelemetry-collector), [Prometheus](https://github.com/prometheus/prometheus), [Langfuse](https://github.com/langfuse/langfuse) | Réutiliser les pipelines existants, sans second SDK exporteur ni stockage concurrent ; vérifier les limites de l'édition libre. |
| Schémas et validation stricte | [Pydantic (MIT)](https://github.com/pydantic/pydantic), [JSON Schema](https://json-schema.org/) | Candidats au prochain lot : garder la politique métier et la validation fail-closed ; tester la parité des champs et types avant migration. |

L'adoption se juge par l'écosystème, la maintenance et les intégrations ;
aucune part majoritaire n'est démontrée par les étoiles GitHub.
Aucune nouvelle dépendance ni licence commerciale introduite par ce lot.

## Frontières et réception

Le transport `scripts/model_eval_http.py` est commun aux deux CLI :
origines fixes, réponses JSON objet bornées à 64 Kio, pas de proxy ambiant,
pas de redirection, ni retry, ni corps d'erreur journalisé. Les deux
adaptateurs conservent leurs routes et leur authentification respective.
Les réponses compressées sont refusées (requête identity) ; vérifier la
compatibilité sur les versions réellement déployées. Les timeouts HTTPX
sont des limites par opération, pas une échéance globale.

Les scripts standalone de Compose gardent leur transport stdlib :
[nabla-compose #581](https://github.com/AlbanAndrieu/nabla-compose/pull/581).
Pas d'import inter-dépôts ni de copie du client d'authentification Digest ;
le même objectif ne justifie pas une dépendance supplémentaire sur TrueNAS.

Recette : `uv run pytest tests/test_model_comparison_config.py tests/test_model_eval_http.py`,
puis L2/L3 et préflight sur la workstation ; tester 401/403/429, absence de
redirect, limites, identité de modèle, export Langfuse et non-régression des
quotas. Runtime NOT_RUN. Aucun changement de modèle, budget, ACL ou prompt.
