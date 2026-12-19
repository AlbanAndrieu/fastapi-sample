# Conception — Chaîne FreshRSS → Langfuse → LiteLLM → FastAPI — H21/F16

## Responsabilités et dépendances

Compose détient cron, FreshRSS et secret HMAC ; FastAPI classe et publie ; Site Alban consomme après réception.

Prompt Langfuse production validé ; clés de transport sans exposition ; plage horaire maîtrisée.

## Décisions

1. Distinguer validation de configuration, collecte GReader, classification et publication réelle dans des étapes opt-in séparées.
2. Assigner à chaque publication un reçu state=published, source, timestamp, expiration et signature sans secret en clair.

## Sécurité et non-objectifs

Aucun article ou titre privé dans les logs, aucun double cron, aucun contournement de budget LiteLLM.

Les tâches ne remplacent pas la preuve CODED/TESTED/DEPLOYED/ACCEPTED par SHA, image, environnement, date, refus et rollback.

## Retour arrière

Conserver les anciennes routes et outils jusqu'à réception indépendante, puis désactiver uniquement le nouveau comportement après décision OWNER. Aucun déploiement implicite.
