# syntax=docker/dockerfile:1

FROM python:3.13-slim-trixie AS dependency-metadata

WORKDIR /dependency
COPY scripts/docker/normalize_dependency_metadata.py /usr/local/bin/normalize-dependency-metadata
COPY pyproject.toml uv.lock ./
RUN python /usr/local/bin/normalize-dependency-metadata pyproject.toml uv.lock

FROM python:3.13-slim-trixie AS builder

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/tmp/uv_cache \
    PYSETUP_PATH=/code \
    VENV_PATH=/code/.venv

WORKDIR /code

# uv delegates Git-backed dependencies to the Git executable. Keep Git confined
# to the builder stage so the production image remains minimal. These transient
# build tools intentionally track the security-updated packages from the pinned
# Debian release instead of coupling the build to repository snapshot versions.
# hadolint ignore=DL3008
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates

# Match the version in mise.toml, mise.lock and CI to keep --frozen builds reproducible.
COPY --from=ghcr.io/astral-sh/uv:0.12.22 /uv /usr/local/bin/uv
# The normalized files differ only when dependency metadata changes. A semantic
# release version bump therefore no longer invalidates the expensive uv layer.
COPY --from=dependency-metadata /dependency/pyproject.toml /dependency/uv.lock ./

# Install only runtime groups. The package-read secret is optional so a normal
# `docker compose build` works for the public dependency graph. Environments
# that require the private GitLab index can still inject the BuildKit secret.
# Check the optional Datadog SDK without initializing its native exporter during build.
RUN --mount=type=secret,id=read-package-token,required=false \
    --mount=type=cache,target=/tmp/uv_cache \
    set -eux; \
    if [ -s /run/secrets/read-package-token ]; then \
      export UV_INDEX_GITLAB_DS_USERNAME=package_read; \
      UV_INDEX_GITLAB_DS_PASSWORD="$(cat /run/secrets/read-package-token)"; \
      export UV_INDEX_GITLAB_DS_PASSWORD; \
    fi; \
    uv sync --frozen --no-install-project --no-default-groups \
      --group base \
      --group api \
      --group api-extra \
      --group api-ai \
      --group api-tracing \
      --group db \
      --group deployment \
      --group encryption \
      --group open_telemetry \
      --group panda \
      --group temporal; \
    /code/.venv/bin/python -c "import cloudflare, truenas_api_client; from importlib.util import find_spec; assert find_spec('ddtrace') is not None, 'Datadog SDK missing'"

FROM python:3.13-slim-trixie AS production

ARG APP_VERSION="dev"
# Full git SHA of the build context, exposed by /v2/version as build_revision.
ARG BUILD_REVISION=""

LABEL name="fastapi-sample" \
      vendor="sample" \
      org.opencontainers.image.source="https://github.com/AlbanAndrieu/fastapi-sample" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${BUILD_REVISION}"

ENV FASTAPI_ENV=production \
    BUILD_REVISION=${BUILD_REVISION} \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYSETUP_PATH=/code \
    VENV_PATH=/code/.venv \
    PATH=/code/.venv/bin:$PATH \
    WEB_CONCURRENCY=1 \
    DATADOG_ENABLED=false \
    DD_TRACE_ENABLED=false \
    DD_PROFILING_ENABLED=false \
    DD_LOGS_INJECTION=false \
    DD_APPSEC_ENABLED=false \
    DD_IAST_ENABLED=false

# Runtime libraries only. Compiler toolchain, Node/npm, editors, network tools,
# pytest and Ansible deliberately stay out of the production image. The Debian
# suite is pinned by the base image; exact package revisions are intentionally
# not pinned because security revisions expire from the live trixie mirrors.
# BuildKit caches package indexes/downloads across local TrueNAS rebuilds.
# hadolint ignore=DL3008
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update \
    && apt-get install -y --no-install-recommends curl libpq5 \
    && groupadd --system --gid 999 jm-python \
    && useradd --system --uid 999 --gid jm-python --home-dir /code jm-python \
    && mkdir -p /code/jm-python/var \
    && chown -R jm-python:jm-python /code

COPY --from=builder --chown=jm-python:jm-python /code/.venv /code/.venv
COPY --chown=jm-python:jm-python nabla/ /code/jm-python/nabla/
COPY --chown=jm-python:jm-python server_all.py /code/jm-python/
COPY --chown=jm-python:jm-python templates/ /code/jm-python/templates/

USER 999:999
WORKDIR /code/jm-python

EXPOSE 8080

HEALTHCHECK --interval=1m --timeout=10s --start-period=60s --retries=5 \
    CMD ["curl", "--fail", "--silent", "--show-error", "http://localhost:8080/health"]

# No --max-requests: with one worker every recycle was a 1-17 min outage on TrueNAS (28/11) while RSS stayed flat.
CMD ["gunicorn", "server_all:app", "-k", "uvicorn_worker.UvicornWorker", "--name", "fastapi-sample", "--threads", "1", "--worker-connections", "1000", "--bind", "0.0.0.0:8080", "--graceful-timeout", "120", "--timeout", "120", "--keep-alive", "5", "--logger-class=nabla.utils.log_config.JMGunicornLogger", "--log-level", "info", "--access-logfile", "-"]
