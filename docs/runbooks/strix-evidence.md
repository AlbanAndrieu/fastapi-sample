# Réception privée Strix

Réutiliser le worker isolé et l'alias `pentest` (voir [runbook Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/feat/strix-pentest-litellm/docs/runbooks/strix-pentest.md)). Strix amont 1.8.1 produit un SARIF natif : pas de convertisseur ad hoc. Aucun appel de Strix depuis le serveur FastAPI, ses routes publiques ou le MCP. Le pilote AISEC existant reste indépendant.

Une fois le scan autorisé et achevé sur une fixture synthétique, transférer `run.json` et `findings.sarif` vers un dossier local hors Git (0700, fichiers 0600, aucun lien symbolique). Depuis le checkout FastAPI :

```bash
python3 scripts/security/strix_report.py --run-dir /chemin/prive/run-strix
```

Le résumé est borné aux compteurs par sévérité/état de couverture et aux empreintes SHA-256. Un run incomplet, une couverture absente ou un fichier non privé sont rejetés. Un rapport sans finding reste soumis à revue. Le rapport brut peut contenir du contenu sensible : ne pas le publier ni l'envoyer sur une route HTTP. Les deux empreintes et une preuve opérateur indépendante du périmètre, modèle, révision, date et isolation sont requises pour réception. L'import DefectDojo idempotent et l'UI CTEM restent NOT_RUN, à raccorder au pipeline H13 après vérification de son parseur et des contrôles d'ingestion. Ne jamais fermer d'anciens findings sur un run incomplet.
