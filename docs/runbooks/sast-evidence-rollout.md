# H13 / SAST-01 — réception et déploiement privé (préparation)

**Statut : PREPARED, NOT_RUN.** Propriétaire du runtime/montage : `nabla-compose`.
Propriétaire de la projection et des tests : `fastapi-sample`.
Cette procédure n'autorise aucun déploiement, scan, import DefectDojo,
nouveau cron, clôture automatique ou changement Cloudflare.

## Contrat et états

- Source **unique**, fichier privé en lecture seule :
  `/run/nabla-ctem/sast-baseline.sarif`.
  Fichier **dérivé** par le CLI SARIF de [Compose #559](https://github.com/AlbanAndrieu/nabla-compose/pull/559),
  jamais un SARIF natif complet ni le reçu DefectDojo.
- **Opt-in :** `HOMELAB_SAST_EVIDENCE_ENABLED=true` (valeur exacte en minuscules).
  Toutes les autres valeurs et l'absence de variable **désactivent** la lecture
  et rendent `NOT_RUN`, même si le fichier existe.
- Propriété fichier : UID du processus FastAPI ou root ; mode 0600,
  parent canonique et non inscriptible par groupe/autres,
  mount read-only. Ne jamais rendre le fichier 0644 pour contourner
  un problème d'UID : corriger l'UID/GID du déploiement.
- Preuve : 2 Mio maximum, 10 000 observations, profil et projet allowlistés,
  empreintes SHA formellement valides, aucune clé JSON dupliquée,
  pas de snippet/URI/patch. Rejet si modification du fichier de plus
  de **48 heures** ou horodatage futur de plus de cinq minutes.
  **Attention :** `mtime` n'atteste pas l'ancienneté réelle du scan ;
  `freshness` et `provenance_verified` restent non vérifiés.
- La route OWNER `GET /api/homelab/sast-evidence` et l'agrégat OWNER
  `GET /api/homelab/ctem-evidence` sont cachés d'OpenAPI.
  Sans session OWNER : 403 / `no-store`, aucun accès au fichier.
  Un rapport accepté : `OBSERVATION_ONLY`, jamais `PASS` global.
  `absent` signifie `not_observed`, jamais `resolved`.
- En l'absence du montage : `NOT_RUN` ; document ou permissions non
  conformes : `UNVERIFIED` ; montage trop ancien :
  `STALE_OR_MISSING_REPORT`. Aucun compteur ne doit être publié
  dans les trois cas.

## Phase 0 — avant toute activation

1. Vérifier la révision `master`, la tête de la PR, les tests requis
   et le `behind=0`. La PR est préparatoire : ne pas la fusionner
   ni désactiver les gates pour passer à la suite.
2. Sur un **clone isolé**, exécuter `python3 -m unittest discover
   -s tests/unit -p 'test_sast_evidence.py' -v` et les tests route ciblés, puis
   les gates du dépôt (L1, L2, L3) avec preuve des SHAs.
3. Côté Compose, produire la baseline avec deux vrais snapshots complets,
   corpus de règles local approuvé et validation du schéma officiel OASIS
   épinglé. Vérifier que les versions du scanner, règles, dépôt et périmètre
   sont comparables. L'artefact dérivé n'est pas réimportable.
4. Consigner côté preuves **privées** : SHA code avant/après, SHA règle,
   SHA des rapports et de la baseline, version du scanner, horodatage,
   politique de rétention, identité de l'agent et résultat des ACL.
   Ne pas placer SARIF natif, source, secrets ou exports bruts dans Git.

## Phase 1 — exemple de configuration (non appliqué)

Ajouter **seulement après recette et revue** au service FastAPI géré par
Compose. Le chemin hôte ci-dessous est à définir dans la configuration
privée de Compose, pas dans Git ou la réponse API :

```yaml
# Exemple à intégrer dans le Compose propriétaire, PAS un déploiement.
services:
  fastapi-sample:
    environment:
      HOMELAB_SAST_EVIDENCE_ENABLED: "true"
    volumes:
      - type: bind
        source: /APPROVED_PRIVATE_HOST_DIRECTORY/sast-baseline.sarif
        target: /run/nabla-ctem/sast-baseline.sarif
        read_only: true
        bind:
          create_host_path: false
```

L'artefact source doit déjà être un fichier régulier autorisé avec
`0600` et UID correct. Préférer une publication atomique dans le
répertoire privé Compose et valider sa compatibilité avec un bind mount
de **fichier** (un remplacement d'inode ne met pas forcément à jour le
fichier monté). Une projection qui devient périmée doit rester périmée,
pas être recopiée en modifiant seulement le `mtime`.
**Aucun volume ni variable n'est modifié par cette PR.**

## Phase 2 — recette négative et observation

| Contrôle | Attendu |
| --- | --- |
| Flag absent ou différent de `true` | `NOT_RUN`, aucun contenu lu |
| OWNER sans montage après opt-in | `NOT_RUN`, compteurs `null` |
| Fichier invalide, public, symlink, doublon JSON | `UNVERIFIED`, compteurs `null` |
| Fichier dépassant 48 h | `STALE_OR_MISSING_REPORT`, compteurs `null` |
| GET anonyme / clé SERVICE sur les deux routes | HTTP 403 et `no-store` |
| Session OWNER valide | HTTP 200, `no-store`, données agrégées seulement |
| Révocation / expiration de session OWNER | Retour HTTP 403 sans I/O de lecture |
| Baseline validée avec `absent` | `not_observed`, `closure_authorized=false` |
| Cloud/public sans autorisation | Aucune preuve privée exposée |

Effectuer la recette depuis les points de vue **LAN** et externe
autorisés, sans envoyer les cookies/jetons, chemins, rapports SARIF
bruts ni les réponses privées dans des tickets publics.
Les sorties API ne certifient pas un scan complet ni un statut
DefectDojo : validation OASIS, provenance et couverture sont des
preuves indépendantes à produire.

## Retour arrière

1. Retirer `HOMELAB_SAST_EVIDENCE_ENABLED` (ou définir `false`) et
   redémarrer le service selon la procédure approuvée Compose.
2. Vérifier en session OWNER que `sast.status=NOT_RUN` dans CTEM et
   que la route SAST directe renvoie `NOT_RUN` (403 anonyme inchangé).
3. Démonter le bind après vérification ; conserver les preuves privées
   sous politique de rétention, sans les republier.
4. Signaler toute divergence entre SHA du scan, version d'image,
   révision catalogue et exposition effective. Ne jamais déduire
   une correction d'une disparition d'observation.

**Acceptation non acquise :** vrai scanner et vraie baseline, montage,
validation OASIS, tests HTTP OWNER/SERVICE, L2/L3 Workstation,
déploiement, analyse d'impact et cycle DefectDojo : `NOT_RUN`.
