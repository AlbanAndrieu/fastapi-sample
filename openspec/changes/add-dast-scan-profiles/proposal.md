## Why

H13/F10 doit distinguer la sécurité de la bordure de celle de l'application. La PR
[#671](https://github.com/AlbanAndrieu/fastapi-sample/pull/671) corrige le mot de
passe de test ZAP ; le rejeu local a reproduit une fausse alerte SQLi 40018 en
présence de réponses 429 sur `/auth/jwt/login`. L'attribution de ces réponses à
Cloudflare en production reste à confirmer. Modifier le mot de passe seul ne
garantit pas la couverture DAST.

## What Changes

- Conserver les scans publics actuels et leurs contrôles de bordure.
- Introduire un profil applicatif interne explicitement autorisé, limité à une
  instance synthétique jetable, hors CI et sans secret de production.
- Mutualiser le contrat de scope ZAP/Nuclei/Strix ; ne pas présenter un adaptateur
  en attente comme un scanner opérationnel.
- Séparer les preuves internes des imports externes et signaler les 429 observés
  comme une couverture incomplète, sans supprimer les alertes bloquantes.
- Reporter toute exception WAF ciblée à une décision indépendante, documentée
  par des preuves. Aucun changement de Cloudflare, Access ou du honeypot.

## Capabilities

### New Capabilities

- `dast-scan-profiles`: sélection de profil, isolation, attribution et couverture
  des scans DAST.

### Modified Capabilities

Aucune.

## Impact

`scripts/security/`, `compose.dast.yaml`, tests et contrats OpenSpec. Extension
du chantier [H13](../receive-ctem-crypto-h13/tasks.md) et dépendance du worker
[DAST agentique](../add-agentic-dast-orchestration/tasks.md). Compose conserve
la propriété de la configuration Cloudflare ; le worker de la workstation
conserve la responsabilité des réceptions connectées. Aucun déploiement.
