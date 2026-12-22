# Conception — Outils WebMCP publics de l'UI FastAPI

## Contexte

Référence : implémentation fusionnée du Site Alban (`lib/webmcp/publicTools.ts`, `components/WebMcpTools.tsx`, #423). Elle enregistre ses outils seulement si `window.toolManager` existe, lit des routes same-origin avec `credentials: "omit"` et filtre chaque résultat par une allowlist explicite de champs. L'UI FastAPI est servie en JavaScript sans build (`nabla/api/assets/`) ; le module reprend le même contrat, pas le même code.

## Objectifs et non-objectifs

Objectifs : donner à un agent du navigateur ce qu'un visiteur anonyme voit déjà, sous forme typée et bornée. Non-objectifs : outils d'écriture, données OWNER/SERVICE, appels vers le LAN, proxy vers le serveur MCP authentifié, nouvelle route, dépendance npm, activation par défaut d'une API expérimentale hors navigateur compatible.

## Décisions

- **Détection** : aucun effet si l'API WebMCP est absente ; le nom exact de l'API suit le brouillon au moment de l'implémentation (même détection que le Site).
- **Sources** : uniquement les routes anonymes existantes, `/api/ui/services` et `/v2/version` (inventaire du 22/12) ; les routes V2 du Site et la topologie publique exigent une clé et restent exclues.
- **Module** : `nabla/api/assets/api-webmcp.js`, importé dynamiquement par `api-health-entry.js` seulement si `window.toolManager.registerTool` existe.
- **Anonymat** : `fetch` same-origin, `credentials: "omit"`, `cache: "no-store"` ; une session OWNER ouverte dans l'onglet n'élève jamais la réponse.
- **Allowlist** : chaque outil retourne une projection explicite (identité `entityRef`, état, version publique) ; jamais `reason` détaillée, observation, sonde, chemin source, IP LAN ou en-tête.
- **États** : un 401/403/404 donne `unavailable`, jamais `down` (`NOT_RUN`/`DENIED` ≠ `DOWN`).
- **Bornes** : nombre de résultats plafonné, filtres d'entrée validés, aucune donnée de tiers non marquée (`untrustedContentHint` si un champ vient d'un tiers).

## Risques et mesures

- Fuite par élévation de cookie : `credentials: "omit"` et test négatif qui échoue si une projection contient un champ hors allowlist.
- API instable (brouillon) : module isolé, chargement conditionnel, suppression triviale.
- Divergence avec le Site : mêmes noms d'outils quand la donnée est la même (`get_homelab_public_status`, `browse_architecture_catalog`), documentés une seule fois.

## Déploiement et retour arrière

PR Draft, L1/L2/L3, puis déploiement Cloud/TrueNAS habituel. Retour arrière : retirer le chargement du module. Réception : navigateur avec l'origin trial, liste des outils et appel de chacun en anonyme puis en session OWNER (même réponse).
