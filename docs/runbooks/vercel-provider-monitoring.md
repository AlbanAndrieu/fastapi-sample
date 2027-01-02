# Vercel — sondes et réception fournisseur

## Identités et secrets

| Projet | Origine publique | Variable FastAPI |
| --- | --- | --- |
| Site Alban | https://www.albanandrieu.com/ | `VERCEL_SITE_ALBAN_BYPASS_SECRET` |
| Site Bababou | https://www.bababou.com/ | `VERCEL_SITE_BABABOU_BYPASS_SECRET` |

Les workflows ZAP des deux dépôts utilisent chacun leur
`VERCEL_AUTOMATION_BYPASS_SECRET`. Référencer la valeur du projet correspondant
dans le coffre approuvé de FastAPI Cloud et TrueNAS. Le scanner privé Compose
utilise `NABLA_ZAP_VERCEL_BYPASS_FILE` pour Site Alban. Ce sont des secrets
Protection Bypass for Automation, pas des jetons API Vercel ni Cloudflare
Access. Préférer une identité monitoring distincte révocable par projet.

Le premier HTTP reste public (429 = échec depuis cette vantage). Le second
envoie le header `x-vercel-protection-bypass` uniquement si nécessaire.
Vercel peut toujours appliquer les mitigations pendant une attaque ;
ne pas créer de règle WAF générale ni relancer en boucle.
Le bypass et Statuspage partagent le budget de la vague : leur expiration
ne doit pas annuler une réponse publique déjà observée. Le statut machine
non vérifié et le statut fournisseur inconnu ne sont pas un succès.

## Statut et contrôles contractuels

- [Statuspage API](https://www.vercel-status.com/api) :
  status.json pour le rollup, summary.json pour composants/incidents.
- [SLA Enterprise](https://vercel.com/legal/sla) : ne pas appliquer à un plan
  Hobby/Pro par défaut ; vérifier le contrat souscrit et ses exclusions.
- [DPA](https://vercel.com/legal/dpa) et
  [sécurité/conformité](https://vercel.com/docs/security/compliance) :
  examiner la version applicable, régions/transferts, sous-traitants,
  mesures organisationnelles et procédures d'incident.
- RPO/RTO : vérifier les objectifs contractuels et ceux de l'application,
  les sauvegardes et tests de restauration. Ne pas déduire une garantie
  d'une fréquence de sonde ou d'un indicateur opérationnel.

## Convergence monitoring

Gatus est le choix prioritaire du homelab : une sonde fournisseur indépendante
peut utiliser l'exemple ci-dessous. Modifier le YAML canonique Compose et
régénérer les consommateurs ; ne pas éditer les artefacts à la main.

```yaml
endpoints:
  - name: Vercel provider status
    group: external-providers
    url: https://www.vercel-status.com/api/v2/status.json
    interval: 300s
    conditions:
      - "[STATUS] == 200"
      - "[BODY].status.indicator == none"
```

Uptime Kuma : monitor HTTP JSON Query, expression `status.indicator`,
valeur attendue `none`. Le moniteur généré HTTP simple ne valide pas
le contenu JSON ; éviter le doublon et une fausse preuve positive.
StatusGator offre l'agrégation et la notification fournisseur :
https://statusgator.com/services/vercel/ ; utile si plusieurs SaaS
sont suivis, mais vérifier coûts et besoin d'un second service.

## Réception OWNER

- Vérifier les deux domaines depuis Cloud et TrueNAS après injection des
  secrets (aucune valeur dans les logs/CLI/UI).
- Comparer HTTP public 429 et résultat autorisé, et vérifier que le second
  ne remplace jamais le premier.
- Activer le relais inverse seulement après réception de
  `CLOUD_EXTERNAL_STATUS_RELAY_ENABLED` (Cloud) et
  `CLOUD_EXTERNAL_STATUS_RELAY_CONSUMER_ENABLED` (TrueNAS), clés
  `CLOUD_EXTERNAL_RELAY_READ_TOKEN` et
  `CLOUD_EXTERNAL_RELAY_SIGNING_KEY` distinctes du relais forward.
  Redis Cloud partagé recommandé ; Redis TrueNAS AOF + fsync always requis.
  Conserver le créneau du relais forward, aucun scheduler supplémentaire.
- Vérifier les axes Cloud WAN, l'âge et le statut Vercel dans la carte
  OWNER depuis TrueNAS ; confirmer que l'anonyme ne voit pas ces axes.
- Rollback : désactiver les flags, retirer les secrets dédiés et revenir
  à la version précédente. Ne pas modifier le WAF ou Redis implicitement.

Réception runtime NOT_RUN dans le snapshot de développement.
