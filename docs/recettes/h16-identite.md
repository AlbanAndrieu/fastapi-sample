# Réception H16 — identité et ESO

## Item

H16 : Compose détient ESO/Talos et la configuration Keycloak ; FastAPI valide les identités. 25 tests Keycloak/device grant PASS le 21/12/2026 ; aucune réception connectée implicite.

## Préconditions

H10 reçu, session Workstation et propriétaire autorisés ; provider ESO existant, realm/client Keycloak et sujets OWNER configurés par leurs responsables. Suivre [l'ADR](../adr-0001-workstation-identity-broker.md) ; aucun nouveau coffre ni retrait prématuré ROPC.

## Commandes

Tests locaux :

```bash
bash scripts/run-pytest-compact.sh tests/unit/test_keycloak_optional.py tests/unit/test_keycloak_owner_access.py tests/unit/test_oidc_device_token.py
```

Sur la Workstation, avec Keycloak configuré et API locale autorisée, le client existant évite l'écriture du jeton :

```bash
python3 scripts/auth/oidc_device_token.py --client-id fastapi-sample-cli --call http://127.0.0.1:8000/keycloak/protected
```

Le code éphémère reste privé. Recetter RBAC/TLS et canari ESO par la procédure Compose revue ; une rotation réelle nécessite autorisation propriétaire distincte.

## Critères d'acceptation

Identité attendue acceptée, issuer étranger et sujets non OWNER refusés, preuve PKCE/device grant ; canari ESO lecture/rotation/restauration reçu sans divulgation. Noter date UTC, SHA/image, environnement et rollback sans jeton ni secret.

## Reçu

NOT_RUN : H10 non reçu, ni accès Keycloak/ESO ni identité propriétaire sur la devbox. Responsable propriétaire Compose/FastAPI ; déclencheur H10 reçu puis session Workstation autorisée. Trace H16 / PR #603.
