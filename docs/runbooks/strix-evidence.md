# Réception privée Strix

Réutiliser le worker isolé et l'alias `pentest` (voir [runbook Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/runbooks/strix-pentest.md)). Strix amont 1.8.1 produit un SARIF natif : pas de convertisseur ad hoc. Aucun appel de Strix depuis le serveur FastAPI, ses routes publiques ou le MCP. Le pilote AISEC existant reste indépendant.

Une fois le scan autorisé et achevé sur une fixture synthétique, transférer `run.json` et `findings.sarif` vers un dossier local hors Git (0700, fichiers 0600, aucun lien symbolique). Depuis le checkout FastAPI :

```bash
python3 scripts/security/strix_report.py --run-dir /chemin/prive/run-strix
```

Le résumé est borné aux compteurs par sévérité/état de couverture et aux empreintes SHA-256. Un run incomplet, une couverture absente ou un fichier non privé sont rejetés. Un rapport sans finding reste soumis à revue. Le rapport brut peut contenir du contenu sensible : ne pas le publier ni l'envoyer sur une route HTTP. Les deux empreintes et une preuve opérateur indépendante du périmètre, modèle, révision, date et isolation sont requises pour réception. L'idempotence réelle dans DefectDojo et l'UI CTEM restent NOT_RUN. Ne jamais fermer d'anciens findings sur un run incomplet.

## Export après revue humaine

Le parseur SARIF générique de DefectDojo classe ses résultats en SAST. Pour ce pilote DAST, le SARIF natif demeure la preuve canonique et le JSON Generic Findings Import ne transporte que les identifiants opaques, une classification CWE/CVE si valide, la sévérité et les attributs DAST/non vérifié. Aucun message, URL, emplacement ou PoC d'origine.

Après revue et validation indépendante des deux empreintes du résumé :

```bash
python3 scripts/security/strix_report.py --run-dir /chemin/prive/run-strix \
  --export-reviewed --approved-run-sha256 "$REVIEWED_RUN_SHA256" \
  --approved-sarif-sha256 "$REVIEWED_SARIF_SHA256"
```

Le fichier nouveau `defectdojo-strix.json` (0600, jamais écrasé) est à transférer uniquement dans l'inbox privée TrueNAS décrite dans le runbook Compose. Revoir son empreinte avant import; les résultats sans empreinte stable, les doublons, les runs incomplets et les rapports vides sont refusés. Aucun import automatique; une empreinte correspondante n'est pas une preuve d'autorisation du périmètre.
