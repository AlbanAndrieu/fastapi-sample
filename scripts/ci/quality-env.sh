#!/usr/bin/env bash
# À sourcer uniquement. Relance une seule fois le script appelant dans un
# environnement minimal : les variables d'un shell interactif (dev.env.sh,
# index Nexus UV_DEFAULT_INDEX/PIP_INDEX_URL…) ne doivent ni casser ni
# modifier la gate. Liste blanche ; le reste est retiré.
quality_isolated_env_exec() {
    [[ "${QUALITY_ENV_ISOLATED:-}" == 1 ]] && return 0
    local -a keep=(QUALITY_ENV_ISOLATED=1)
    local name
    while IFS= read -r name; do
        case "${name}" in
            HOME | USER | LOGNAME | SHELL | PATH | LANG | LANGUAGE | TERM | TMPDIR | TMP | TEMP | TZ | \
                HTTP_PROXY | HTTPS_PROXY | ALL_PROXY | NO_PROXY | \
                http_proxy | https_proxy | all_proxy | no_proxy | \
                LC_* | XDG_* | SSH_AUTH_SOCK | GNUPGHOME | NO_COLOR | FORCE_COLOR | \
                GIT_* | PRE_COMMIT* | QUALITY_* | MISE_* | UV_CACHE_DIR | UV_PYTHON* | \
                CI | GITHUB_* | RUNNER_* | AGENT_EXECUTION_MODE)
                keep+=("${name}=${!name}")
                ;;
        esac
    done < <(compgen -e)
    exec env -i "${keep[@]}" bash "$@"
}
