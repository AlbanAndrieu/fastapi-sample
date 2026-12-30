## Context

Le WAF peut correctement limiter des tentatives répétées tandis que ZAP
interprète une variation de réponse comme une injection. Le profil externe
mesure la bordure réelle ; le profil interne évalue le comportement d'une
application isolée. Aucun des deux ne remplace l'autre.

## Goals / Non-Goals

**Goals :** garder les politiques de scan bloquantes, rendre le scope explicite,
tester les refus hors ligne et dissocier les preuves applicatives et externes.

**Non-Goals :** désactiver la protection du honeypot, intégrer des secrets LAN,
ouvrir une route directe de production, lancer automatiquement des attaques,
certifier une couverture complète à partir d'un rapport vide.

## Decisions

1. **Contrat commun.** `dast_profiles.py` produit un plan NOT_RUN sans accès
    réseau. Matrice d'adaptateurs : ZAP TrueNAS/Cloud externes existants, Nuclei
    Cloud existant, ZAP interne ; Nuclei et Strix internes attendent le worker
    isolé. Strix externe interdit. Le runner externe historique conserve son CLI.
2. **Isolation.** Le profil interne refuse CI et GitHub Actions. Il exige le
    mode workstation et une confirmation explicite, un réseau Docker bridge
    interne dédié, des identités de conteneurs autorisées et étiquetées, aucune
    publication de port, aucun volume persistant, réseau supplémentaire,
    privilège, device ou capability ajoutée. Les dépendances synthétiques
    PostgreSQL/Redis n'emploient que les tmpfs prévues. Le préflight tourne sur
    le même réseau, sans proxy, sans redirection ni jeton Access, et refuse les
    références OpenAPI non locales. L'identité réseau et des membres est
    vérifiée à nouveau avant lancement. Ce contrôle Docker ne remplace pas
    l'attestation de segmentation/egress du worker.
3. **Fixture.** `compose.dast.yaml` est indépendant de la pile de production,
    opt-in, sans port hôte, avec images préchargées et identifiants synthétiques
    jetables explicitement fournis. Le démarrage effectif, migrations,
    compatibilité de l'image, négatifs réseau et routes authentifiées restent
    à réceptionner ; le Keycloak synthétique n'est pas un IdP opérationnel.
4. **Preuves.** Le même fichier de règles ZAP (dont 40018 FAIL) s'applique.
    Les rapports internes expurgés vont dans un répertoire privé neuf hors
    dépôt, jamais dans l'import externe. Les rapports bruts temporaires ne
    sont pas publiés. Le résumé externe garde son format historique enrichi
    par `dastProfile` et `coverageState`. Une 429 observée par la règle 100000
    donne `rate_limited` et une sortie non nulle ; un rapport absent/invalide
    ou une erreur du scanner ne prouve rien. `report_received` signifie
    seulement rapport reçu, pas couverture exhaustive. Les findings externes
    partiels restent utiles pour le tri, mais ne doivent pas clôturer une
    vulnérabilité. Le handoff externe refuse les cinq surfaces non vérifiées :
    chaque reçu est lié au profil, à l'empreinte du rapport minimisé, au SHA,
    au run et à la tentative GitHub. Le workflow exige les deux politiques
    vertes et les cinq reçus attendus (TrueNAS racine/API/OpenAPI et Cloud
    API/OpenAPI) avant de publier le ZIP historique. Les 429 détectées, les
    reçus absents, étrangers, périmés ou invalides restent bloquants.
    L'engagement séparé, l'identification du digest de l'image servie et
    des requêtes réellement testées restent des résidus H13 ; aucune
    autorisation de clôture ni preuve de complétude exhaustive.
5. **WAF.** Externe sans exception ; interne sans passage Cloudflare. Si des
    événements Cloudflare corrélés par heure, Ray ID et règle démontrent que
    le rate limit empêche une recette nécessaire, Compose pourra proposer une
    exception temporaire, limitée à l'hôte et à l'identité authentifiée d'un
    scanner (jamais au User-Agent seul ni au honeypot), excluant uniquement le
    contrôle concerné et préservant les autres protections. Elle nécessite
    revue, retour arrière et réception indépendante.

## Risks / Trade-offs

- Différence entre images déployées : pas de conclusion inter-profils sans
  correspondance du SHA/digest et scope.
- WAF/Access peuvent limiter la couverture externe ; c'est un résultat de
  bordure à conserver, non une preuve de SQLi ou d'absence de SQLi.
- Une fixture mal préparée peut refuser des routes ; le code échoue fermé
  et ne bascule jamais sur le LAN ou la production.
- Le scan interne actif reste local et manuel. Les garde-fous ne prouvent
  pas à eux seuls l'absence de toute route d'egress.

## Migration Plan

Aucune migration de données. Le CLI externe et les workflows existants restent
compatibles. Le plan hors ligne peut être obtenu par :
`python3 scripts/security/dast_profiles.py --scanner zap --profile internal --target fixture`.
La recette du profil interne attend la validation du worker et de la fixture.
Rollback : retirer le profil optionnel et son contrat ; conserver les règles
WAF externes, les politiques ZAP et la correction #671.
