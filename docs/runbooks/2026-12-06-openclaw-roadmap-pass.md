# Passe roadmap 2026-12-06

CI_ROUGE : `Compatibility tests` (planifié, run 47614880793), job `macos-latest`.

- Cause probable : `${var,,}` (bash 4) dans `scripts/agent-source-snapshot.sh` et
  `scripts/truenas-runtime-evidence.sh`, absent de `/bin/bash` 3.2 de macOS.
  Les journaux du job sont inaccessibles (403 du proxy) : cause non confirmée.
- Correctif : minuscules via `tr`, garde `test_scripts_avoid_bash4_case_conversion`.

| item | classe | blocage | question ou commande de réception |
| --- | --- | --- | --- |
| CI_ROUGE macOS | RUNTIME | Réception NOT_RUN : le workflow planifié n'a pas été relancé | `gh workflow run "Compatibility tests"` (mainteneur) après merge |
