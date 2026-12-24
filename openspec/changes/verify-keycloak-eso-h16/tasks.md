# Tâches — Identité Keycloak et secrets ESO/Talos — H16

## 1. Résidus à réceptionner

- [ ] 1.1 Comparer realm, clients et sujets OWNER entre Cloud et TrueNAS sans exporter des jetons.
- [x] 1.2 [CODE] Tester device grant/PKCE, mauvais issuer, JWKS indisponible et scopes refusés sur API/MCP (tests `test_oidc_device_token`, `test_keycloak_owner_access`, `test_owner_jwt_algorithm_confusion` ; réception runtime NOT_RUN).
- [ ] 1.3 Recevoir SecretStore/ESO Talos via Compose : TLS, RBAC, rotation et restauration sur canari.
- [ ] 1.4 Conserver Cloudflare Access en bordure, rollback et ROPC tant que la recette complète manque.

## 2. Validation et clôture

- [x] 2.1 Valider ce changement avec `openspec validate verify-keycloak-eso-h16 --strict` (CLI épinglé dans `openspec/tooling`). Valide le 24/12/2026 ; le job « Validate OpenSpec contracts (strict) » rejoue ce contrôle à chaque modification.
- [ ] 2.2 Enregistrer les statuts `CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN` et leurs preuves au SHA exact ; n'archiver qu'après réception datée et décision humaine.

Une tâche OpenSpec représente un reste à faire, pas un redéveloppement d'une PR déjà fusionnée.
