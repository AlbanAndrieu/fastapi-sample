# Inventaire des skills de développement

Révision de départ : `5b77e3e9ef46088b19a573c5a1d9ca8ffdb5240d` (01/01/2027).

- `.agents/skills/` : 19 skills actifs après retrait de l'alias local et de pfSense.
- `nabla/deepagents/skills/` : 4 skills applicatifs, inchangés.
- Exact HEAD : `local-first-github-head` uniquement.
- pfSense : [archive historique](archive/2027-01-01/pfsense-api-debugging.md) ;
  l'infrastructure reste du ressort de [Compose](https://github.com/AlbanAndrieu/nabla-compose/blob/master/.agents/skills/pfsense-api-debugging/SKILL.md).
- Passes roadmap : [skill canonique OpenClaw](https://github.com/AlbanAndrieu/nabla-openclaw/blob/master/workspaces/coder/skills/nabla-roadmap-pass/SKILL.md)
  et [adaptateur FastAPI](../.agents/skills/nabla-roadmap-loop/SKILL.md) ;
  aucune activation du pilote avant PT-01.

## Intégrité du verrou

Les six champs vides de `skills-lock.json` ont été calculés sur les dossiers
versionnés (pas sur une version amont supposée). Algorithme v2
[skills/hash.ts](https://github.com/vercel-labs/skills/blob/main/src/skills/hash.ts) :
SHA-256 sur les fichiers installables triés par chemin UTF-8, encadrés par
`path NUL longueur NUL contenu`, CRLF vers LF pour le texte ; exclusion de
`metadata.json`, `.git`, `__pycache__`, `__pypackages__`.
Ne pas présenter une empreinte locale comme preuve de provenance amont.

Les empreintes existantes Sentry et Supabase correspondent. L'empreinte
`security-audit` épinglée à `c1c8a8c1471069fb0e188eeaff69b8e8db6564a8`
diffère du dossier versionné (hash recalculé :
`d8a28fb9915bc7d13888cbb0543dbe3bbaff48ce3cf6cf7d1cfba39b88c92b28`).
Six fichiers divergent du commit amont : SKILL.md, report-schema.json,
validate-coverage-ledger.cjs et son test, validate-findings.cjs et son test.
Le verrou amont demeure inchangé : ne pas écraser les adaptations de sécurité
sans revue. FastAPI doit rapprocher les diffs, vérifier les tests des
validateurs, puis décider d'un pin amont ou d'un fork explicitement maintenu.
