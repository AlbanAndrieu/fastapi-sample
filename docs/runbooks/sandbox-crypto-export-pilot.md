# H04 / H13 — VM sandbox, revue cryptographique et export

Détail déplacé tel quel depuis la roadmap active (05/12, contrat de 16 000 octets) ;
la roadmap ne garde que statut, propriétaire et prochaine preuve.

- **Recette VM — PLANIFIÉ, runtime NOT_RUN.** `ansible-workstation` possède
  le rôle KVM/libvirt [#50](https://github.com/AlbanAndrieu/ansible-workstation/pull/50)
  et la preuve d'isolation HP-02. Compose possède le contrat HP-10 et
  DefectDojo. FastAPI fournit un sujet de test synthétique, sur un SHA figé.
  Après validation du démarrage, du contrôle HP-02 et de la restauration
  des overlays, préparer une image invitée vérifiée avec ses dépendances
  disponibles hors ligne. Exécuter un smoke FastAPI sur boucle locale,
  sous limites CPU/RAM/disque/temps, avec données et identités factices.
  Coordonner `security-audit` depuis le poste de confiance et n'exécuter
  dans l'invité que les contrôles autorisés, sous isolation du processus.
  Prouver l'absence de LAN, WAN, accès hôte et secrets, puis consigner SHA,
  empreinte image, durées et résultat de la restauration. Le 05/12, aucune
  VM du lab ni image de base observée, et élévation refusée dans la session.
  Prochaine preuve opérateur : provisionnement prévu dans le runbook,
  démarrage, contrôle HP-02 depuis le sujet, compteurs de l'hyperviseur
  puis restauration.
- **Talos / GPU — DIFFÉRÉ, propriétaire Compose.** Le lab de référence
  reste sur workstation, en CPU. Un pilote KubeVirt distinct ne devient
  éligible qu'après preuve de KVM sur un worker dédié, isolation réseau et
  stockage, budget de ressources et restauration. Le passthrough GPU
  demande une décision d'architecture séparée, avec IOMMU et arbitrage
  des charges. La protection `hostdev` du lab existant reste en vigueur.
- **Crypto classique et post-quantique — revue ciblée source effectuée
  sur `b176a94a`, contrôles runtime et validation FIPS NOT_RUN.** FastAPI
  possède la politique de clés des jetons et le choix du hachage des mots
  de passe. Compose et les opérateurs des liaisons possèdent les preuves
  TLS, les fournisseurs cryptographiques et le chiffrement au repos.
  Acceptation privée : inventaire par liaison et usage, vérification des
  certificats et des clés avec fixtures, négociation du groupe d'échange
  sur chaque segment retenu, module/version/environnement et certificat
  CMVP pour toute allégation FIPS 140-3. Corréler avec SP 800-52, SP 800-57,
  FIPS 203/204/205 et IR 8547. Les écarts détaillés restent privés.
- **Traçabilité — pilote d'export TESTED, propriétaire Compose.** Le
  05/12, import HTTP 201 et relecture de deux identifiants distincts du
  pilote dans le Test privé. Synthèse HTML servie sur Apache LAN, HTTP 200,
  et accès sans assertion refusé sur le relais local. Le
  run privé conserve le JSON canonique et le Markdown. Valider le schéma
  et la couverture, promouvoir uniquement les artefacts assainis et
  autorisés par un canal hors bande, puis réutiliser l'export
  [Generic Findings de Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/f9df625f/scripts/security/export-security-audit-findings.py).
  Pour la recette issue de la VM, prouver le réimport sans doublon avec
  identifiants stables, le maintien des pistes comme non vérifiées et
  l'absence d'envoi depuis l'invité.
  Publier dans Git le protocole et le statut, avec les preuves détaillées
  dans le dossier privé et le suivi dans DefectDojo.

## CRYPTO-01 — 07/12
- Corriger les deux requêtes HTTPS demo qui désactivaient la vérification TLS ; CA interne à distribuer par propriétaire, jamais de fallback insecure.
- Consommer les reçus privés [H13 Compose](https://github.com/AlbanAndrieu/nabla-compose/pull/542) par entityRef/catalogRevision ; exposer uniquement les agrégats OWNER (classique, PQ transport, PQ signature, UNKNOWN, fraîcheur) et absence/refus distincts. Aucune clé/empreinte, IP ou rapport brut côté public. Intégration API et recette runtime NOT_RUN.
