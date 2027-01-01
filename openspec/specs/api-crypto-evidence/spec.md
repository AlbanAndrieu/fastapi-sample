## Purpose

Ce document spécifie les exigences de preuve cryptographique pour les assets API, tels que testés via les tests JavaScript.

## Requirements

### Requirement: Installation conditionnelle du panneau crypto (OWNER authentifié)
- Le panneau crypto MUST être installé uniquement lorsqu’un OWNER est authentifié.
- L’installation ne s’effectue pas pour un accès simplement readable.
#### Scenario: H13_crypto_panel_is_installed_only_with_an_authenticated_OWNER
- **WHEN** la configuration et l’environnement JS valident la présence, l’appel et l’installation du panneau selon le niveau d’authentification
- **THEN** seules les conditions OWNER installent les surcouches crypto ; toute autre configuration ne les active pas.
- Test exact : `tests/js/api-crypto-evidence.test.mjs::H13 crypto panel is installed only with an authenticated OWNER`

### Requirement: Gestion claire des preuves absentes ou périmées
- Aucune preuve absente, stale ou non vérifiée NE DOIT être considérée comme conforme.
#### Scenario: no_report_or_stale_evidence_is_not_silently_mapped_to_compliant
- **WHEN** un état de preuve est 'NOT_RUN' ou la preuve est manquante
- **THEN** le statut reste explicitement non conforme ou non vérifié.
- Test exact : `tests/js/api-crypto-evidence.test.mjs::no report or stale evidence is not silently mapped to compliant`

### Requirement: Conservation des incertitudes et couverture
- Le statut DOIT préserver les incertitudes de couverture et de politique quand la preuve privée est valide.
#### Scenario: valid_private_evidence_preserves_coverage_and_policy_uncertainties
- **WHEN** des segments de preuve présentent des incertitudes
- **THEN** la synthèse et la couverture du statut les conservent sans les masquer.
- Test exact : `tests/js/api-crypto-evidence.test.mjs::valid private evidence preserves coverage and policy uncertainties`

### Requirement: Absence de fuite de champs inconnus ou dangereux
- Toute donnée inconnue, champ secret ou compteur non sécurisé MUST être filtré et NE PEUT apparaître dans le statut ou l’interface publique.
#### Scenario: unknown_source_fields_and_unsafe_counters_cannot_surface_in_the_UI
- **WHEN** un segment contient un champ secret ou un compteur artificiel/unsafe
- **THEN** la synthèse n’intègre jamais ces champs ; tout statut suspect n’est pas vérifié.
- Test exact : `tests/js/api-crypto-evidence.test.mjs::unknown source fields and unsafe counters cannot surface in the UI`

### Requirement: Liens de rapport uniquement vers des dépôts publics
- Tous liens ou assets de synthèse DOIVENT pointer vers des référentiels publics revus.
#### Scenario: scan_and_DefectDojo_links_point_only_to_reviewed_public_repositories
- **WHEN** la synthèse de rapport inclut des liens pour TLS, SSH ou DefectDojo
- **THEN** tous les liens mènent à des dépôts GitHub publics ou UI DefectDojo, excluant toute adresse LAN ou privée.
- Test exact : `tests/js/api-crypto-evidence.test.mjs::scan and DefectDojo links point only to reviewed public repositories`