# External provider assurance — Vercel

## Pourquoi

Un HTTP 429 sur Site Alban ou Site Bababou ne doit pas devenir vert parce
qu'un automate ou le fournisseur a répondu. L'observation anonyme, le résultat
autorisé, le statut public du fournisseur et le risque contractuel sont
indépendants. Les preuves WAN doivent aussi être disponibles côté TrueNAS.

## Changements

- Réutiliser le type de secret Vercel de ZAP, par projet, uniquement dans les
  sondes serveur et sur les origines HTTPS déclarées.
- Rendre le refus HTTP visible même si le bypass répond 2xx.
- Lire le Statuspage public à cadence bornée ; afficher l'état et un lien.
- Séparer l'exposition homelab de la revue SLA, RPO/RTO, RGPD/DPA et transferts.
- Réutiliser le relais inverse signé et ses axes v1 ; conserver les observations
  fraîches entre vagues et partager le producteur Cloud via Redis.
- Étudier la convergence Gatus, Uptime Kuma et StatusGator sans triple polling.

## Impact

FastAPI et Compose (moniteurs et secrets). Aucune désactivation du WAF,
création d'identité, exposition LAN, mutation de Redis ou mise en production
implicite. Réception OWNER des secrets et du relais directionnel distinct.
