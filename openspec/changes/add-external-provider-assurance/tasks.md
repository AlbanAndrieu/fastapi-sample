# Tâches — EXT-01 / H05

- [x] 1.1 [CODE] Sonde Vercel exacte, secret dédié, statut HTTP anonyme distinct
  et statut fournisseur borné/cache ; tests de redirections et absence de fuite.
- [x] 1.2 [CODE] Revue du risque fournisseur et lien statut dans la carte ;
  conserver les échecs de politique et les limites contractuelles.
- [x] 1.3 [CODE] Partage Redis du producteur inverse et conservation des preuves
  non périmées, même révision et identité ; projection OWNER distincte.
- [ ] 1.4 [CODE] Contrôles complets CI et validation OpenSpec au SHA exact.
- [x] 1.5 [CODE] Budget partagé de la vague : préserver HTTP lorsque le
  bypass ou Statuspage expire ; conserver l'autre axe déjà observé.
- [ ] 2.1 [OWNER] Configurer les secrets ZAP par projet depuis le coffre approuvé,
  sur Cloud et TrueNAS ; ne jamais réutiliser un secret Cloudflare.
- [ ] 2.2 [OWNER] Activer les deux flags du relais inverse après réception des
  clés distinctes, Redis Cloud et TrueNAS durable AOF/fsync always, mêmes
  révisions catalogue, egress et images. Vérifier la vue OWNER sans réveil.
- [ ] 2.3 [CODE] Converger les moniteurs Gatus : HTTP 429 négatif, fournisseur
  Statuspage JSON séparé ; éviter une projection AutoKuma HTTP seulement.
- [ ] 2.4 [OWNER] Revoir contrat/plan, SLA, RPO/RTO, RGPD/DPA et régions ;
  réception Cloud/TrueNAS sur SHA déployés et contrôle des coûts.
