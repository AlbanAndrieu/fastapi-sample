# Conception — Restitution des preuves privées du Deception Lab

## Décision

Consommer un contrat versionné expurgé de Compose ; réutiliser Catalogue V2, RoutePolicy OWNER, projection CTEM et UI existante. Pas de nouveau collecteur guest, pas d'API publique de données brutes ni de détails OWNER sur site public.

## Contraintes

Réutiliser les composants et les contrats natifs ; aucune nouvelle instance permanente sans justification de capacité. Échantillons et marqueurs strictement synthétiques. Ne pas présumer qu'un code fusionné est déployé. Les actions connectées et les transitions nécessitent une autorisation opérateur distincte, un périmètre et un rollback approuvés. Pas d'accès guest au SI, aux clés ni au réseau de production.

## Réception et retour arrière

Preuve privée par contrôle : SHA/code et version installée, date UTC, environnement et provenance, résultat attendu/réel, refus négatifs et restauration. Référencer l'ID d'origine dans le reçu. En cas d'échec ou information manquante, rester NOT_RUN/BLOCKED ; ne pas réactiver automatiquement un service.
