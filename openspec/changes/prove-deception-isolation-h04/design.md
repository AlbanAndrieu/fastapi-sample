# Conception — Isolation du Deception Lab — H04

## Responsabilités et dépendances

Compose est responsable du confinement ; FastAPI fournit les vues privées assainies ; OWNER réceptionne.

H10 et contrôle d'identité H16 reçus ; simulation bénigne uniquement.

## Décisions

1. Exiger pour chaque HP un reçu daté, une identité de test et un retour arrière.
2. Conserver les protections indépendantes du modèle, du proxy LiteLLM et des canaris synthétiques.

## Sécurité et non-objectifs

Pas d'exposition WAN, de cible tierce, de secret réel ou de relâchement des politiques réseau.

Le code et une CI verte ne prouvent pas le déploiement. Chaque reçu conserve environnement, SHA/image, heure UTC, point de vue, résultat attendu/réel et rollback ; `NOT_RUN`, `DENIED`, `SKIPPED` ne sont pas `PASS`.

## Retour arrière

Garder les services et contrats existants tant que les reçus sont incomplets. Les changements de configuration et migrations runtime exigent une décision du propriétaire du dépôt concerné ; aucune activation implicite dans cette PR.
