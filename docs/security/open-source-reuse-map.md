# Revue des briques open source réutilisables — FastAPI / CTEM (12/12/2026)

> Décision de conception, **pas** un déploiement. Priorités locales H05 → H17
> inchangées. Aucun service supplémentaire, compte SaaS, export brut ni
> permission n'est autorisé par cette revue.
>
> Critères : code et licence libres identifiables, communauté et maintenance
> établies, compatibilité avec les formats publics, fonctionnement local,
> faible coût RAM/CPU et non-duplication de la stack existante. Les étoiles
> GitHub sont un signal imparfait ; aucune solution ne représente
> littéralement « la majorité » des utilisateurs open source.

## Objectifs communs trouvés dans le code

| Objectif transversal / duplication constatée | Projet open source reconnu et source | Décision pour ce dépôt |
| --- | --- | --- |
| Lecture de fichiers privés et parsing de JSON borné : SAST et crypto avaient deux contrôles OS/JSON différents | **CPython** (stdlib `os`/`stat`/`json`), [Pydantic](https://github.com/pydantic/pydantic) (MIT), [python-jsonschema](https://github.com/python-jsonschema/jsonschema) (MIT) | **Mutualiser localement** les quelques contrôles fichiers sans ajouter de daemon. Pydantic reste le validateur des DTO métier ; `jsonschema` contrôle les documents suivant une spécification publiée. Aucun de ces projets ne prouve l'origine des fichiers. |
| Format des résultats SAST, déduplication et historique | [SARIF OASIS 2.1.0 Errata 01](https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/) (standard), [Opengrep](https://github.com/opengrep/opengrep) (LGPL-2.1) | **Conserver uniquement le pilote Opengrep existant**, sans l'étendre automatiquement : fork OSS récent dont l'adoption est moins établie que celle des briques majeures. Garder le SARIF **natif** pour DefectDojo et le dérivé assaini pour CTEM ; faire valider le natif par `python-jsonschema` sur le schéma OASIS épinglé, sans parseur maison. Une généralisation exige une revue comparative de maturité. |
| Cycle de vie des vulnérabilités, reimport, régression, déduplication, MTTR | [OWASP DefectDojo Community Edition](https://github.com/DefectDojo/django-DefectDojo) (BSD-3-Clause) ; [Dependency-Track](https://github.com/DependencyTrack/dependency-track) (Apache-2.0) pour risque **SBOM** | **Réutiliser DefectDojo** comme système de référence pour les findings. Dependency-Track est une alternative spécialisée pour composantes/SBOM, **pas** un second gestionnaire à déployer sans besoin prouvé. Le `sast-reimport.json` n'est qu'un reçu, jamais une seconde base de vulnérabilités. |
| SBOM, vulnérabilités dépendances, politique de releases | [Syft](https://github.com/anchore/syft) (Apache-2.0), [Trivy](https://github.com/aquasecurity/trivy) (Apache-2.0), [OSV-Scanner](https://github.com/google/osv-scanner), [Renovate](https://github.com/renovatebot/renovate) (**AGPL-3.0**) | Préférer les **scanners et Renovate déjà intégrés** ; formats **CycloneDX** et **SPDX** ; n'ajouter Syft/OSV-Scanner qu'après inventaire de la couverture et du coût marginal. Vérifier les obligations de licence AGPL de Renovate selon le mode d'exploitation. Ne jamais fabriquer une seconde base de CVE. |
| Probes externes, DAST et attribution de scans | [ZAP](https://github.com/zaproxy/zaproxy) (Apache-2.0), [Nuclei](https://github.com/projectdiscovery/nuclei) (MIT) | **Conserver** les adaptateurs et workflows existants. `X-Nabla-Scan` est une métadonnée falsifiable, pas une authentification ni une exception WAF. Un 403/429 demeure `DENIED`/`INCOMPLETE`. |
| Ressources, actifs physiques, composants, services, dépendances | [Backstage](https://github.com/backstage/backstage) (Apache-2.0), [NetBox](https://github.com/netbox-community/netbox) (Apache-2.0) | **Backstage V2** reste la source déclarative de services dans Compose ; **NetBox** référence les actifs matériels et liens. Rapprocher par `entityRef`/identité NetBox ; ne pas inventer une autre CMDB ni exposer le LAN depuis Cloud. |
| Traces, mesures, collecte et historisation de preuves | [OpenTelemetry Collector](https://github.com/open-telemetry/opentelemetry-collector) (Apache-2.0), [Prometheus](https://github.com/prometheus/prometheus) | **Réutiliser l'observabilité existante** pour mesures/provenance des runs ; ne pas lancer une base ou un collecteur redondant sur TrueNAS. Séparer observation, fraîcheur et état confirmé ; ne jamais exporter des finding bruts ou chemins privés dans les métriques. |
| Posture cloud et contrôles de configuration | [Prowler](https://github.com/prowler-cloud/prowler) (Apache-2.0), [Trivy](https://github.com/aquasecurity/trivy) (Apache-2.0) | **Conserver Prowler/Trivy** comme sources plutôt que réécrire leurs règles en Python. Agréger leurs résultats assainis, avec SHA/horodatage et couverture, en évitant les scans dupliqués. |

## Patron commun retenu

```text
Producteur OSS / catalogue Compose
    → artefact brut privé (hors API FastAPI)
    → schéma officiel + preuve de run authentifiée (propriétaire Compose)
    → lecture privée bornée (helper stdlib FastAPI)
    → projection allowlistée SAST / crypto / CTEM
    → HTTP OWNER + no-store / observabilité sans findings
    → contrôleur DefectDojo responsable du cycle de vie
```

**Extraction réalisée** : `nabla/api/private_evidence_file.py`
centralise lecture sans symlink, fichier régulier/UID/0600, parent privé,
taille bornée, `nlink == 1`, double `fstat`, identité inode visible,
rejet des clés JSON dupliquées et de NaN/Infinity. Les projections conservent
leurs règles propres : **SAST** mtime 48h et opt-in ; **crypto** date
`generated_at` 24h. L'outil ne fournit ni signature, ni attestation,
ni workflow de remédiation. Les fonctions de projection restent séparées.

## Contrats de revue et étapes ultérieures

- **H05/H17 d'abord** : démontrer comparabilité Cloud/TrueNAS, identité V2
  et sources, sans régression de l'état de santé observé.
- **H13** : tester les anciens scénarios SAST et crypto et les nouveaux
  cas de fichier concurrent/permission/JSON ; vérifier les routes OWNER
  et le mode `NOT_RUN` quand montage désactivé.
- **Compose** : vérifier UID réel, publication atomique du répertoire en RO,
  schéma SARIF OASIS épinglé, attestations de scan et catalogue V2.
- **DefectDojo** : vérifier indépendamment le Test stable, la réimportation
  terminée, la non-clôture et la réouverture ; ne pas transformer
  `absent` en `resolved`.
- **Avant un outil additionnel** : documenter preuve de besoin non couvert,
  version/digest, licence OSS et transitive, maintenance/activité, mémoire/CPU,
  test de retrait et impact de sécurité. Sans cela, **réutiliser l'existant**.

**États** : `CODED` sur branche de travail ; L1 sur checkout complet,
CI au SHA final, L2/L3 Workstation, TrueNAS, DefectDojo et acceptation
sont `NOT_RUN` tant qu'ils ne sont pas prouvés.

## H05 — validation des observations et agrégation (suite)

- **Validation d'entrée** : [CPython json](https://docs.python.org/3/library/json.html), [Pydantic](https://github.com/pydantic/pydantic) et [python-jsonschema](https://github.com/python-jsonschema/jsonschema). Le comparateur hors ligne conserve la stdlib et une validation explicite des nombres finis ; pas de nouvelle dépendance. Pydantic pour DTO API et JSON Schema pour contrats inter-dépôts, pas de nouveau format.
- **Index et agrégation** : [CPython collections.Counter](https://docs.python.org/3/library/collections.html#collections.Counter), [Backstage](https://github.com/backstage/backstage) pour l'identité déclarative et [Prometheus](https://github.com/prometheus/prometheus) pour les séries temporelles. Réutiliser un index de services validé pour compter et comparer ; aucune CMDB ou base de métriques supplémentaire. Un âge invalide est absent, pas zéro ; un état de board de type invalide est rejeté.
- **Réception** : tests synthétiques du comparateur, puis preuves Cloud/TrueNAS autorisées au SHA déployé ; aucune observation en direct ni nouveau service dans cette passe.

## REUSE-02 — fraîcheur des preuves H05 et catalogue H17 (12/12/2026)

| Besoin commun observé | Projet libre et établi | Adoption sans nouvelle infrastructure |
| --- | --- | --- |
| Inventaire de services, révision et identité déclarative | [Backstage Software Catalog](https://github.com/backstage/backstage) — CNCF incubating | Garder le contrat V2 et `catalogRevision` ; seul le catalogue est déclaratif. La copie `bootstrap-snapshot` reste une *fallback*, jamais une preuve d'inventaire live. |
| Horodatage, fraîcheur et provenance multi-sources | [OpenTelemetry](https://github.com/open-telemetry/opentelemetry-specification) — CNCF graduated ; [Prometheus](https://github.com/prometheus/prometheus) | Réutiliser les métriques/observations existantes. Les horloges manquantes/non finies ne valent jamais zéro ; ne pas créer un second entrepôt ni exposer une preuve privée via l'API publique. |
| JSON strict des snapshots et schéma des messages | [CPython `json`](https://docs.python.org/3/library/json.html), [Pydantic](https://github.com/pydantic/pydantic), [python-jsonschema](https://github.com/python-jsonschema/jsonschema) | Privilégier les primitives stdlib du comparateur hors ligne, Pydantic pour DTO API et JSON Schema pour les artefacts versionnés ; pas de parseur de spécification maison ni de nouvelle dépendance. |
| Rapprochement service↔machine | [NetBox](https://github.com/netbox-community/netbox) et Backstage | Le catalogue Compose garde les déclarations, NetBox les actifs ; ne jamais déduire un lien de la seule étiquette UI. |

**Refactoring minimal appliqué** : un seul validateur d'âge fini partagé
dans la projection Health V2 pour les clock probes et snapshots ;
le comparateur H05 rejette les JSON ambigus et dispose des gates
`--require-live-catalog` / `--require-provenance` sans changer les routes,
services ni dépendances. Les contrôles sont indépendants des preuves runtime.
