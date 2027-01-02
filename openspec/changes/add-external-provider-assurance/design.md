# Conception

- Identité canonique et domaine exact : `component:default/site-alban` /
  `www.albanandrieu.com` ; `component:default/site-bababou` /
  `www.bababou.com`. Le catalogue V2 reste l'autorité.
- La sonde anonyme est prioritaire. 401/403/429 marquent l'échec de l'accès
  public depuis cet observateur (pas la preuve d'une panne mondiale).
  Une seconde sonde utilise le même type de bypass que ZAP, seulement si le
  secret dédié au projet est configuré et le DNS global validé. Pas de
  redirection de l'en-tête ni de secret dans la réponse.
- Le statut public Vercel est une observation fournisseur et non un SLA :
  GET `https://www.vercel-status.com/api/v2/status.json`, borne 2 s/16 Kio,
  cache 300 s par runtime, sans timer additionnel. Un statut fournisseur vert
  ne répare jamais une sonde HTTP rouge. Indicateur et instant seulement.
- Le relais Cloud vers TrueNAS maintient le DTO v1 signé. HTTP reste le
  verdict anonyme ; l'axe token représente le bypass observé. Stockage Cloud
  partagé signé avec TTL et CAS quand Redis est configuré ; pas de repli local
  silencieux en cas d'indisponibilité. Les vagues tournantes conservent
  les observations directes encore fraîches (âge originel, même révision).
  TrueNAS lit dans son créneau existant, contrôle les identités et le rejeu,
  et n'affiche les preuves qu'au propriétaire.
- SLA : vérifier le plan et ses exclusions ; RPO/RTO : objectifs de reprise
  propres à l'application, sauvegardes et tests ; RGPD : DPA applicable,
  sous-traitants, régions/transferts, mesures de sécurité et incidents.
  Aucun contrat client ni conformité ne sont attestés par le code.
