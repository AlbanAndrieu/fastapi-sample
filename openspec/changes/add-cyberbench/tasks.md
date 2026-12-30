# Tâches — Nabla CyberBench (CB-01/05/07)

## 1. P0 — protocole et mesures

- [x] 1.1 [CODE] Créer le corpus synthétique 120 cas et oracles indépendants ; valider couverture, provenance, absence de données réelles et lock du holdout. **CODED/TESTED hors ligne (28/12)** : `evals/cyberbench/`, 120 cas + 8 de mise au point, oracles séparés à vérité terrain écrite, manifeste SHA-256 épinglé, validateur et 13 tests ciblés. Revue indépendante humaine des labels/ambiguïtés avant qualification réelle ; aucune mesure de modèle.
- [x] 1.2 [CODE] Étendre le runner Promptfoo et le profil de comparaison existants avec oracle déterministe, smoke, répétitions et candidats locaux ; simuler refus, erreurs, abstention et cellules absentes sans réseau. Primitif de score JSON/justification par références et détection de marqueur CODED/TESTED ; préparation des 8/360 cellules et score matriciel par domaine/global CODED/TESTED sur reçus Promptfoo simulés (8 tests matriciels, 21 au total). Refus, erreurs, cache/troncature, doublon, cellule absente, proposition d’outil et fuite sont non compensables ; aucun PASS de qualification. Maintenance du 28/12 : classification et compteurs dédupliqués (échec Ruff C901 reproduit), tests des reçus mal typés et priorités de transport. Oracles reformatés par Biome, égalité JSON avec le parent vérifiée avant mise à jour des empreintes ; données, labels et révision logique inchangés. **CODED/TESTED (29/12)** : profil isolé `--cyberbench smoke|holdout` raccordé au runner existant, plan hors ligne 8 ou 368 appels par candidat (8 smoke + 360 holdout), un seul candidat explicite en live/preflight, alias proposés et clés dédiées, référence cloud GPT-4.1 uniquement sur opt-in, config Promptfoo sans outils ni fallback, smoke bloquant, transport partagé et reçus privés temporaires. 7 tests supplémentaires (42 tests de comparaison + 21 corpus/matrice PASS) ; Ruff épinglé PASS. Réception effective du transport, métriques runtime et absence d’actions externes restent NOT_RUN (1.4), aucune qualification PASS. Contrat agrégé et seuils de qualification : voir 1.3.
- [x] 1.3 [CODE] Définir schémas `cyberbench/v1` et `cyberbench-public/v1`, agrégateur métriques/critères et fixtures de contrat ; tests de fuite, doublon, null et lots incomplets. **CODED/TESTED hors ligne (31/12)** : contrat Pydantic fermé et génération JSON Schema, cohérence des compteurs globaux/domaines, seuils déterministes, mesures indisponibles null, projection pure sur lot synthétique complet explicitement revu et référencé. 7 tests de contrat ; aucune qualification PASS (recommandations et actions non mesurées). Publication atomique et conservation du dernier instantané restent 2.2 ; attestation du runtime reste 1.4.
- [ ] 1.4 [OWNER] Recetter les routes et capacités réellement disponibles avec Compose/Workstation ; lancer le lot local autorisé, puis cloud synthétique uniquement si autorisé. Mesures et qualification NOT_RUN.

## 2. P1 — assistance CTEM et publication

- [ ] 2.1 [CODE] [AFTER:1.3] Implémenter l'enrichissement en lecture seule sur fixtures DefectDojo/V2/avis ; distinguer applicabilité, incertitude, doublons et recommandations needs_validation. Tester ACL et absence d'écriture.
- [ ] 2.2 [CODE] [AFTER:1.3] Générer la projection publique synthétique versionnée et testable hors ligne ; tests de refus et conservation du dernier instantané.
- [ ] 2.3 Recetter les sources H17/H05/H13 au SHA déployé, sans import automatique ; revue humaine et export public explicite. NOT_RUN.

## 3. P2/P3 — assistant SOC et étude XDR

- [ ] 3.1 [CODE] [AFTER:2.1] Concevoir un assistant d'incident read-only sur fixtures de Compose, contrat de preuve et refus d'action ; conserver états d'alerte indépendants.
- [ ] 3.2 Recevoir les sources d'intrusion H13/H05 et identité H16 ; H04 pour tout scénario de laboratoire connecté ; comparer couverture endpoint/réseau/IAM et justifier les lacunes avant extensions. NOT_RUN.

## 4. Contrôles

- [ ] 4.1 Valider OpenSpec strict, tests et gates natives au SHA exact ; recevoir séparément DEPLOYED/ACCEPTED et ne pas archiver sans preuves.
