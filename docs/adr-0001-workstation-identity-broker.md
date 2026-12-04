# ADR 0001 — Broker d'identité poste de travail : Entra ID et Keycloak

Date : 2026-12-04. Statut : **proposé**. Périmètre : fastapi-sample en local
sur la workstation Ubuntu 26.04 ; le poste lui-même relève d'`ansible-workstation`.

## Contexte

- fastapi-sample connaît un seul fournisseur d'identité : Keycloak
  (`python-keycloak`, optionnel, 503 s'il n'est pas configuré).
- `POST /keycloak/login` reçoit identifiant et mot de passe, puis appelle le
  *Resource Owner Password Credentials grant* (`nabla/auth/service.py`). Ce flux
  est retiré d'OAuth 2.1, fait transiter le mot de passe par l'API et ne gère ni
  la MFA ni la fédération : un compte Entra ID ne peut pas l'utiliser.
- `GET /keycloak/protected` valide le jeton via `userinfo` : un aller-retour
  vers Keycloak à chaque appel, et seuls les jetons Keycloak sont acceptés.
- Le compte Microsoft personnel donne un tenant **Entra ID Free, sans licence
  Intune**.

## Options évaluées pour le poste

| Option | Verdict |
|---|---|
| `intune-portal` + `microsoft-identity-broker` | **Rejetée pour l'instant.** Sans licence Intune, l'inscription échoue. Support officiel d'Ubuntu 26.04 non confirmé. Code fermé, services root, télémétrie. |
| `microsoft-identity-broker` seul | Différée : SSO MSAL sans jeton lié à l'appareil, gain marginal pour un seul utilisateur. |
| authd (Canonical, broker `msentraid` ou OIDC) ou SSSD `id_provider = idp` | Hors périmètre fastapi-sample : modifie PAM/NSS, à traiter comme rôle opt-in dans `ansible-workstation` avec compte local de secours. |
| **Keycloak broker d'Entra ID** (*identity brokering* OIDC) | **Retenue.** |

## Décision

1. **Keycloak reste le seul émetteur de confiance pour fastapi-sample.** Entra ID
   est déclaré dans le realm comme *Identity Provider* OIDC, avec une app
   registration Entra mono-tenant et un redirect URI
   `https://<keycloak>/realms/<realm>/broker/entra/endpoint`. Un seul `iss`, un
   seul JWKS : le code applicatif ignore la provenance du compte.
2. **Le développement local utilise le device authorization grant (RFC 8628)**
   via `scripts/auth/oidc_device_token.py`, avec un client Keycloak **public**
   (`fastapi-sample-cli`, *OAuth 2.0 Device Authorization Grant* activé,
   *Direct Access Grants* désactivé). Le mot de passe et la MFA restent dans le
   navigateur ; le script ne reçoit jamais de mot de passe. Le client
   confidentiel de l'API (`KEYCLOAK_CLIENT_SECRET`) n'est jamais réutilisé côté
   CLI.
3. **Suite (non faite dans ce lot)** :
   - valider les jetons localement avec la JWKS du realm (`iss`, `aud`, `exp`,
     `azp`) au lieu de `userinfo` ;
   - retirer `POST /keycloak/login` (ROPC) une fois le script adopté ;
   - réévaluer l'option Intune quand un essai Intune Plan 1 est disponible et
     que 26.04 figure dans la matrice de support Microsoft.

## Mode d'emploi local

```bash
export KEYCLOAK_SERVER_URL=https://<keycloak> KEYCLOAK_REALM=<realm>
python3 scripts/auth/oidc_device_token.py --client-id fastapi-sample-cli \
  --call http://127.0.0.1:8000/keycloak/protected
```

Le script affiche l'URL et le code de vérification. Sur la page Keycloak,
choisir « Microsoft » pour passer par Entra ID. Sans `--call`, le jeton est
écrit sur stdout (`TOKEN=$(…)`) et jamais sur disque.

Entra ID en direct (pour une API protégée par Entra, pas pour fastapi-sample
tant que le point 3 n'est pas fait) : `--issuer
https://login.microsoftonline.com/<tenant-id>/v2.0` avec une app registration
« Allow public client flows » activé, ou plus simplement
`az account get-access-token --scope api://<app-id>/.default`.

Garde-fous du script : HTTPS obligatoire hors loopback ; les endpoints
découverts doivent rester sur l'origine de l'émetteur ; aucune redirection
suivie ; le jeton n'est envoyé (`--call`) qu'à `127.0.0.1`, `::1` ou
`localhost`.

## Conséquences

- Aucun paquet Microsoft ni changement PAM sur le poste.
- Configuration Keycloak manuelle à faire (IdP Entra + client public) : pas de
  realm-as-code dans ce dépôt.
- Le jeton Keycloak issu d'une fédération Entra porte les claims Keycloak : les
  mappers d'IdP décident de `preferred_username` et `email`.
