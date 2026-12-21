# Réception H13 — résumé privé Strix

## Item

H13 / DAST-01/04/05, PR #603. Cette fiche applique le [contrat existant](../runbooks/strix-evidence.md) ; elle ne lance aucun scan et ne remplace pas les tâches [OpenSpec](../../openspec/changes/add-agentic-dast-orchestration/tasks.md).

## Préconditions

- Responsable : propriétaire FastAPI depuis la Workstation autorisée.
- Worker isolé DAST-02 et alias privé DAST-03 reçus ; périmètre synthétique, modèle et révision vérifiés indépendamment.
- Scan explicitement autorisé et terminé ; `run.json` et `findings.sarif` natifs conservés hors Git, répertoire 0700, fichiers 0600, sans lien symbolique.
- Checkout de la PR au SHA à réceptionner. Aucun rapport brut dans GitHub ou Telegram.

## Commandes

Depuis le checkout FastAPI, remplacer le chemin par le dossier privé reçu :

```bash
python3 scripts/security/strix_report.py --run-dir /chemin/prive/run-strix
```

## Critères d'acceptation

- Sortie 0 uniquement pour une preuve complète et des fichiers privés ; sortie 2 pour une preuve invalide.
- Résumé limité aux compteurs et empreintes ; couverture distincte des vulnérabilités.
- Même sans finding, état `needs_review`, jamais acceptation ni fermeture automatique.
- Conserver SHA du lecteur, date UTC, empreintes, preuve indépendante du scope, modèle et isolation. Réimport DefectDojo et UI restent des tâches OpenSpec séparées, sans import implicite.

## Reçu

NOT_RUN le 21/12/2026 : la devbox ne dispose ni des artefacts privés ni de la réception du worker et du modèle. Le propriétaire FastAPI exécute cette fiche après réception DAST-02/03 ; joindre uniquement le reçu expurgé à la PR #603 et à H13.
