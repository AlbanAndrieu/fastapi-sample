# Conception — Réception CTEM/SAST/DAST et crypto — H13/F10

## Responsabilités et dépendances

Compose collecte, FastAPI projette, DefectDojo suit, OWNER réceptionne.

Sources et SHA H17/H05 cohérents ; ressources de test autorisées, UID et montages privés.

## Décisions

1. Exiger deux séries de scans datées avec SHA, cible, point de vue et catégorie de finding.
2. Lire les rapports en RO/UID/0600 via OWNER/SERVICE bornés ; n'exposer aucun finding brut.

## Sécurité et non-objectifs

Pas de DAST non autorisé, de contournement de WAF, de fermeture automatique ni de constat SKIPPED=PASS.

Le code et une CI verte ne prouvent pas le déploiement. Chaque reçu conserve environnement, SHA/image, heure UTC, point de vue, résultat attendu/réel et rollback ; `NOT_RUN`, `DENIED`, `SKIPPED` ne sont pas `PASS`.

## Retour arrière

Garder les services et contrats existants tant que les reçus sont incomplets. Les changements de configuration et migrations runtime exigent une décision du propriétaire du dépôt concerné ; aucune activation implicite dans cette PR.
