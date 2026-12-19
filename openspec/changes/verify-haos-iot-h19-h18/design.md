# Conception — HAOS puis inventaire IoT — H19/H18

## Responsabilités et dépendances

Compose et HAOS détiennent le runtime et les appareils ; FastAPI n'en projette que des états assainis.

H19 acceptée avant H18 ; aucun pilote radio/volet/alarme avant contrôle.

## Décisions

1. Privilégier sauvegarde neuve restaurée, versions OS/Core/Supervisor et rollback.
2. Dériver les identifiants physiques du propriétaire Compose/NetBox et jamais d'un titre FastAPI.

## Sécurité et non-objectifs

Pas de réinstallation HAOS, achat, mutation IoT ni redémarrage de l'ancienne App TrueNAS.

Le code et une CI verte ne prouvent pas le déploiement. Chaque reçu conserve environnement, SHA/image, heure UTC, point de vue, résultat attendu/réel et rollback ; `NOT_RUN`, `DENIED`, `SKIPPED` ne sont pas `PASS`.

## Retour arrière

Garder les services et contrats existants tant que les reçus sont incomplets. Les changements de configuration et migrations runtime exigent une décision du propriétaire du dépôt concerné ; aucune activation implicite dans cette PR.
