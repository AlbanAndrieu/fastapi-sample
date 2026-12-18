# ADR 0002 — Compose TrueNAS et son runbook dans le dépôt applicatif

Date : 2026-10-30. Statut : **accepté** (décision du propriétaire).

## Contexte

Le runtime TrueNAS de fastapi-sample était décrit dans `nabla-compose`
(`apps/sample`), loin du code qu'il déploie. Deux copies du Compose et du
runbook divergeaient.

## Décision

- `compose.yml` à la racine de ce dépôt est le fichier Compose principal du
  runtime TrueNAS ; la section « FastAPI Sample on TrueNAS » du `README.md`
  est son runbook.
- `nabla-compose` les consomme via son sous-module `apps/fastapi-sample`
  (`apps/sample` retiré le 2026-10-31) : aucune seconde copie à aligner.
- Le développement local utilise `docker-compose.yaml`, toujours avec `-f`,
  car `compose.yml` est prioritaire par défaut.

## Conséquences

- Toute modification du runtime TrueNAS passe par une PR de ce dépôt, puis
  une mise à jour du sous-module dans `nabla-compose`.
- Le reste de l'exploitation (pfSense, Cloudflare, Sentry auto-hébergé,
  scripts d'appliance) reste dans `nabla-compose` : ne pas le recopier ici.
