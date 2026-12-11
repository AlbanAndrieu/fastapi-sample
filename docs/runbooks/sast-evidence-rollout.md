# H13 / SAST-01 — réception et déploiement privé (préparation)

**Statut : PREPARED, NOT_RUN.** Propriétaire du runtime/montage : `nabla-compose`.
Propriétaire de la projection et des tests : `fastapi-sample`.
Cette procédure n'autorise aucun déploiement, scan, import DefectDojo,
nouveau cron, clôture automatique ou changement Cloudflare.

## Contrat et états

- Source SARIF **dérivée**, fichier privé en lecture seule :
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

### P0b — cohérence du reçu de réimport (pré-déploiement)

Le CLI de [Compose #559](https://github.com/AlbanAndrieu/nabla-compose/pull/559)
produit également un reçu local **distinct**, uniquement après rapprochement
des réponses du contrôleur DefectDojo :
`/run/nabla-ctem/sast-reimport.json`. Le consommateur FastAPI le lit dans
les **mêmes** conditions : opt-in exact, 0600, UID approuvé, parent privé,
moins de 48 heures ; les deux sources sont indépendamment `NOT_RUN`,
`UNVERIFIED` ou périmées en cas d'indisponibilité.

La vue OWNER `GET /api/homelab/ctem-evidence` expose
`sast_correlation` sans information de finding ni chemin local.
Elle rapproche exclusivement :
- `after_revision` de la baseline et `revision` du reçu ;
- `afterReportSha256` *déclaré* dans la baseline (projeté comme
  `native_report_sha256`) et `report_sha256` du reçu DefectDojo.

Le SHA de la **baseline dérivée** (`baseline_sha256`) n'est pas le SHA
du **rapport natif** et ne doit pas servir à cette comparaison.
`CORRELATED_UNVERIFIED` indique un accord formel entre deux JSON privés,
**pas** un import vérifié, une couverture complète, une remédiation ou une
autorisation de déploiement. `MISMATCH`, `POLICY_REVIEW_REQUIRED`,
`RECONCILE_REQUIRED`, `UNVERIFIED`, `NOT_RUN` et
`STALE_OR_MISSING_REPORT` bloquent toute admission automatisée.
Une violation de politique ne doit pas être cachée par une baseline absente.
`closure_authorized`, `import_authorized` et
`deployment_authorized` demeurent toujours `false`.

Avant tout montage et après publication d'une paire de preuves approuvée,
exécuter depuis le checkout FastAPI **autorisé** le préflight en lecture
seule (aucun réseau, import, scanner ou modification de fichier) :

```bash
HOMELAB_SAST_EVIDENCE_ENABLED=true \
  python3 -m scripts.security.sast_evidence_preflight --check \
    --expect-revision "$APPROVED_COMMIT_SHA" \
    --expect-native-report-sha256 "$APPROVED_NATIVE_SARIF_SHA256" \
    --expect-baseline-sha256 "$APPROVED_BASELINE_SHA256" \
    --expect-catalog-revision "$APPROVED_CATALOG_REVISION" \
    --expect-test-id "$APPROVED_DEFECTDOJO_TEST_ID"
```

**Mode recommandé pour la recette privée (sans pins dans les arguments) :**
préparer un fichier JSON d'approbation **indépendant** dans un répertoire
canonique privé de la workstation/TrueNAS autorisée, hors de
`/run/nabla-ctem`. Les clés exactes sont `revision`,
`native_report_sha256`, `baseline_sha256`, `catalog_revision`
(`sha256:` suivi de 64 hexadécimaux) et `test_id` (entier strictement
positif). Les valeurs doivent provenir d'une revue indépendante du scanner,
du catalogue V2 et du Test DefectDojo ; ne pas recopier celles de la réponse
CTEM. Un simple JSON signé par aucune autorité ne constitue pas une attestation.

```bash
# Exemple local uniquement, sur machine autorisée après revue humaine.
# Le répertoire existe déjà, est canonique et non inscriptible par
# groupe/autres ; le fichier approuvé appartient à root ou à l'UID du CLI.
umask 077
HOMELAB_SAST_EVIDENCE_ENABLED=true \
  python3 -m scripts.security.sast_evidence_preflight --check \
    --approved-pins-file /APPROVED_PRIVATE_REVIEW_DIRECTORY/approved-pins.json
```

Le fichier d'approbation doit être **régulier 0600**, avoir au plus
8 Kio, être récent (moins de 48 heures), ne contenir ni champ supplémentaire,
ni clé dupliquée, ni valeur JSON non finie, et ne doit pas être un lien
symbolique. Le préflight réutilise la lecture privée bornée déjà
appliquée aux preuves SAST ; chemin manquant ou illisible :
`PINS_UNVERIFIED`, sortie 2, aucune action. Une fois le JSON lu,
les attentes incomplètes ou malformées restent refusées.
L'option `--approved-pins-file` est **exclusive** des cinq options
`--expect-*`. Ces dernières restent disponibles pour compatibilité,
mais leurs valeurs apparaissent dans la ligne de commande et peuvent
être consignées par le shell ou la supervision ; privilégier le fichier
privé de revue. Un fichier placé dans le même montage que les rapports
n'est pas considéré comme une preuve indépendante.

Le préflight imprime **uniquement** les statuts et concordances
booléennes, jamais les empreintes/IDs attendus. Les **cinq valeurs**
SHA du commit, SHA du SARIF natif, SHA de la baseline, révision du
catalogue V2 et ID du Test DefectDojo doivent être obtenues et validées
depuis des **preuves approuvées indépendantes** du contenu des deux
fichiers montés. Un copié-collé des valeurs issues de ces seuls fichiers
ne prouve rien. Aucun jeton ni secret n'est nécessaire.
**Sans les cinq valeurs, sortie `PINS_REQUIRED` ou `PINS_INCOMPLETE`
et code 2** ; valeur malformée `PINS_INVALID` et code 2 ; divergence
`PIN_MISMATCH` et code 2. Code 0 = deux fichiers cohérents avec
les cinq attentes déclarées, **pour examen humain seulement**.
Il ne certifie ni la provenance ni la couverture, et n'autorise
aucun déploiement, import ou clôture.
Ne pas transférer dans une CI hébergée les rapports natifs ou les chemins
réels de montage. Sans montage réel, le test local attendu est `NOT_RUN`.

Pour une publication atomique, privilégier **un bind RO du répertoire**
qui contient `sast-baseline.sarif` et `sast-reimport.json` au lieu
de deux binds de fichiers. Le répertoire hôte est privé (mode 0700,
UID autorisé), les fichiers réguliers sont 0600, chaque publication
s'effectue avec un fichier temporaire privé et remplacement atomique.
Le lecteur vérifie l'identité de l'inode **avant et après** lecture
ainsi que la stabilité des métadonnées (taille, mtime/ctime ns, droits).
Une publication concurrente, y compris à taille identique, doit rendre
`UNVERIFIED`, jamais `OBSERVATION_ONLY`.
La vérification ne remplace ni une signature cryptographique ni la
preuve d'authenticité de Compose. Le propriétaire de la mutation
est **Compose**, non FastAPI.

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
        source: /APPROVED_PRIVATE_HOST_DIRECTORY
        target: /run/nabla-ctem
        read_only: true
        bind:
          create_host_path: false
```

Les **deux** artefacts doivent déjà être des fichiers réguliers
`0600`, appartenant à l'UID autorisé ; le répertoire hôte est privé
`0700` et le montage demeure RO. Tester explicitement que la
publication atomique par Compose est visible dans le conteneur,
que les deux chemins restent fixes et qu'une lecture concurrente
ne crée pas de preuve faussement corrélée.
Une preuve périmée reste périmée : ne jamais recopier un ancien
rapport en modifiant seulement son `mtime`.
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
