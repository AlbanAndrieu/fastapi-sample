# Audit et réception — agent pass fastapi-sample (05/12/2026)

**Source contrôlée :** `master@746b96d4dcd8d908ec9109ee8f2e74a340f41dd8`.
La liste de lecteurs est **conditionnelle**, non une mesure de sessions réelles.
Pour recalculer la taille de chaque source depuis un clone, lancer
`python3 scripts/agent-pass-triage.py inventory` ; les références de skills ne
sont pas chargées automatiquement. Les messages programmés de `nabla-openclaw`
ne sont **pas** versionnés dans ce dépôt : taille et modèle d'exécution **NON_VÉRIFIÉS**.

## Inventaire des textes potentiellement chargés

| Fichier ou groupe | Taille initiale (octets) | Lecteurs possibles |
| --- | ---: | --- |
| `AGENTS.md` | 4 484 | GPT-4.1, GPT-5.3-Codex, Claude |
| `CLAUDE.md` | 257 | Claude |
| `.codex/config.toml` | 99 | GPT-5.3-Codex |
| `agents.toml` | 120 | Cursor / modèle configuré (inconnu) |
| `docs/agent-execution-playbook.md` | 7 425 | Les trois, conditionnel |
| `.agents/skills/local-first-quality/SKILL.md` | 3 809 | Les trois, conditionnel |
| `.agents/skills/local-first-quality/references/local-quality-details.md` | 9 077 | Les trois, à la demande |
| `.agents/skills/local-first-github-head/SKILL.md` | 3 913 | Les trois, conditionnel |
| `.agents/skills/local-first-head-validation/SKILL.md` | 430 | Les trois, alias |
| `.agents/skills/fastapi/SKILL.md` | 13 502 | Les trois, API |
| `.agents/skills/fastapi-cloud/SKILL.md` | 14 663 | Les trois, cloud |
| `.agents/skills/frontend-design/SKILL.md` | 9 398 | Les trois, UI |
| `.agents/skills/homelab-runtime-status/SKILL.md` | 1 547 | Les trois, runtime |
| `.agents/skills/homelab-service-contract/SKILL.md` | 5 444 | Les trois, catalogue |
| `.agents/skills/langfuse/SKILL.md` | 7 812 | Les trois, IA |
| `.agents/skills/pfsense-api-debugging/SKILL.md` | 23 936 | Les trois, hérité / à la demande |
| `.agents/skills/pytest-contract-testing/SKILL.md` | 5 344 | Les trois, tests |
| `.agents/skills/python-appservice-deploy/SKILL.md` | 2 785 | Les trois, déploiement |
| `.agents/skills/redis-async-lifecycle/SKILL.md` | 2 756 | Les trois, Redis |
| `.agents/skills/security-audit/SKILL.md` | 22 038 | Les trois, audit |
| `.agents/skills/sentry-workflow/SKILL.md` | 1 871 | Les trois, Sentry |
| `.agents/skills/setup-pre-commit/SKILL.md` | 2 268 | Les trois, hooks |
| `.agents/skills/supabase-postgres-best-practices/SKILL.md` | 2 576 | Les trois, DB |
| `.agents/skills/supabase/SKILL.md` | 11 946 | Les trois, DB |
| `.agents/skills/web-design-guidelines/SKILL.md` | 1 237 | Les trois, UI |
| `.opencode/agents/fastapi-maintainer.md` | 953 | OpenCode / modèle configuré |
| `.opencode/agents/quality-reviewer.md` | 1 076 | OpenCode / modèle configuré |
| `.opencode/commands/continue-pr.md` | 1 832 | OpenCode / modèle configuré |
| `.opencode/commands/publish-local.md` | 835 | OpenCode / modèle configuré |
| `.opencode/commands/quality-fix.md` | 904 | OpenCode / modèle configuré |
| `.opencode/commands/review-local.md` | 593 | OpenCode / modèle configuré |
| `.opencode/commands/roadmap-next.md` | 1 032 | OpenCode / modèle configuré |
| `.github/agents/copilot.agent.md` | 294 | GitHub Copilot / modèle inconnu |
| `config/prompts/nabla-homelab-rss-relevance.txt` | 822 | LLM RSS, pas agent de maintenance |
| `docs/openwebui-workspace-prompt.md` | 3 894 | OpenWebUI / modèle inconnu |
| `nabla/deepagents/skills/*/SKILL.md` | 1 662 + 2 107 + 805 + 1 111 | DeepAgents / modèle configuré |
| `promptfooconfig.yaml` | 8 025 | Promptfoo (test), modèles configurés |
| `.agents/skills/security-audit/report-schema.json` | 15 358 | Validation d'audit, non préchargé |
| `job.nomad` | 18 663 | Nomad (déploiement), pas un message agent |

Les références supplémentaires sous `.agents/skills/*/references/`, les
workflows `.github/workflows/*` et les gabarits de skills ne sont pas des
instructions systématiquement lues. L'inventaire exhaustif dynamique les
énumère quand le dépôt est présent.

## Classification des règles — lignes de la base initiale

| fichier:ligne | règle | classe / destination |
| --- | --- | --- |
| `AGENTS.md:8` | Ne pas pousser sur `master`, ni révéler de secrets | GARDE-FOU → `snapshot`/`check_guard` et tests |
| `AGENTS.md:8` | Distinguer CODED/TESTED/DEPLOYED/ACCEPTED/NOT_RUN | DÉTERMINISTE → `report` |
| `AGENTS.md:9` | H05 avant H17 | DÉTERMINISTE → `OWNER_PRIORITY` |
| `AGENTS.md:10` | Justifier un résiduel, owner, preuve | JUGEMENT → prose |
| `AGENTS.md:14` | Worktree autonome, lock protégé | GARDE-FOU → snapshot/worktree et gate canonique |
| `AGENTS.md:15` | Distinguer SSH et tests locaux | JUGEMENT → prose compacte |
| `AGENTS.md:16` | L0 et taille du contexte | DÉTERMINISTE → `agent-task-context.py` existant |
| `AGENTS.md:17` | Test ciblé avant gate large | DÉTERMINISTE → `REPOSITORY_GATES` |
| `AGENTS.md:21` | PR compatible en premier | DÉTERMINISTE → `pr_state` |
| `AGENTS.md:22` | HEAD, base, synchronisation | DÉTERMINISTE → `snapshot`/`git` |
| `AGENTS.md:23` | L1 d'abord | DÉTERMINISTE → `check --gate l1` |
| `AGENTS.md:24` | L2/L3 sur checkout local | DÉTERMINISTE → `check --gate l2/l3` |
| `AGENTS.md:25` | CI HEAD exact, pas d'auto-merge | GARDE-FOU → `report` + aucun appel merge |
| `AGENTS.md:26` | Image/SHA et runtime autorisé | JUGEMENT → preuve d'acceptation |
| `CLAUDE.md:3` | Importer AGENTS | DÉTERMINISTE → adaptation Claude |
| `.agents/skills/local-first-quality/SKILL.md:19-23` | Batching, remédiation | JUGEMENT → skill |
| `.agents/skills/local-first-quality/SKILL.md:28-32` | Branches et rebase exact | DÉTERMINISTE → `snapshot`, pas de rebase autonome |
| `.agents/skills/local-first-quality/SKILL.md:37-41` | États CI et report | DÉTERMINISTE → `report` |
| `.agents/skills/local-first-quality/SKILL.md:47-50` | Commandes de porte | DÉTERMINISTE → `REPOSITORY_GATES` |
| `docs/agent-execution-playbook.md:65-75` | Priorité PR/rebase/lease | DÉTERMINISTE/GARDE-FOU → script et gate existant |
| `.opencode/commands/continue-pr.md:8-9` vs `AGENTS.md:21` | Exige Draft vs PR ouverte compatible | CONTRADICTION → PR ouverte réutilisée, mise en Draft avant modification |
| `.opencode/commands/roadmap-next.md:20-25` vs `AGENTS.md:9,21` | L'agent choisit la tâche vs ordre propriétaire | CONTRADICTION → PR compatible, puis master rouge, puis H05 → H17 |
| `retour nabla-openclaw, 05/12` | Une attente unique devenue NOT_RUN | ANECDOTE → `test_one_wait_is_not_not_run_and_no_duplicate_long_job` |
| `retour nabla-openclaw, 05/12` | Master rouge ignoré | ANECDOTE → `test_master_red_never_green_or_silent` |
| `retour nabla-openclaw, 05/12` | Test rouge laissé en suggestion | ANECDOTE → `test_red_gate_must_not_be_downgraded_to_suggestion` |
| `retour nabla-openclaw, 05/12` | Émoji vert sur CI rouge | ANECDOTE → `test_red_ci_never_green_or_silent` |

## Porte, sécurité, limites

Depuis la **racine du clone `fastapi-sample`** :

```bash
python3 scripts/agent-pass-triage.py start
python3 scripts/agent-pass-triage.py check --gate l1
python3 scripts/agent-pass-triage.py check --gate l2
python3 scripts/agent-pass-triage.py check --gate l3
python3 scripts/agent-pass-triage.py report
python3 -m unittest discover -s tests/unit -p 'test_agent_pass_triage.py'
```

Les opérations longues restent dans un worker local, état sous `.git` indexé
par SHA, sans redémarrage du même gate. `check` attend au plus 110 secondes.
Un `EN_COURS` ne peut pas être traduit en `NOT_RUN`. Aucun lancement depuis
`master` ni arbre sale ; tout changement de workflow est bloqué dans ce
pass même avec une variable d’environnement « approved ». Une revue humaine
hors du pass reste nécessaire.
Aucun contournement de hook, de revue ou de contrôle sécurité.

La configuration gateway est un **exemple**, propriété de `nabla-compose`, non
un déploiement. La chaîne demandée est Codex → Claude → GPT-4.1.
Les budgets par modèle LiteLLM **nécessitent une licence Enterprise**.
Sans preuve de licence, l'application de ces plafonds est `NOT_RUN` et la chaîne
de fallback ne doit pas recevoir de clé payante illimitée. Pour une clé
restreinte, après validation de la licence, utiliser le schéma `/key/generate` :
`{"model_max_budget":{"agent-codex":{"budget_limit":1.20,"time_period":"1d"},"agent-claude":{"budget_limit":2.00,"time_period":"1d"},"agent-gpt41":{"budget_limit":0.40,"time_period":"1d"}}}`.
Sans Enterprise, définir au minimum `max_budget` et `budget_duration` sur
des clés isolées et vérifier les limites chez chaque fournisseur ; ces plafonds
globaux **ne remplacent pas** les limites par modèle, et le routage automatique
payant doit rester désactivé tant que ces limites ne sont pas prouvées.
`reasoning: true` pour Codex et Claude, `--thinking medium` pour Codex,
`drop_params: true` pour les fournisseurs sans paramètre de raisonnement.
Ce sont des plafonds *proposés*, non des quotas appliqués.
Références : [fallbacks](https://docs.litellm.ai/docs/router/learn/reliability),
[budgets par modèle](https://docs.litellm.ai/docs/proxy/per_model_budgets).

## Validation trois modèles (SHA de référence)

| Modèle | Durée | Coût | Résultat |
| --- | --- | --- | --- |
| GPT-4.1 | NOT_RUN | NOT_RUN | NOT_RUN — pas d'exécution connectée |
| GPT-5.3-Codex (`--thinking medium`) | NOT_RUN | NOT_RUN | NOT_RUN — pas d'exécution connectée |
| Claude | NOT_RUN | NOT_RUN | NOT_RUN — pas d'exécution connectée |

Sur la Workstation : lancer **la même tâche** trois fois, sur le **même SHA**,
une worktree propre par modèle, avec clés LiteLLM restreintes et distinctes ;
tracer la durée monotone, `usage`/spend du modèle réellement servi, le nombre
de tests réparés et les sorties `start/check/report`. Ne jamais confondre
fallback fournisseur et modèle effectivement facturé. Le résultat ne devient
`TESTED` qu'après la collecte des preuves locales signées du SHA testé.
