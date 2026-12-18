# fastapi-sample

FastAPI reference service for REST APIs, MCP/A2A integrations and homelab
observability.

- **Production:** <https://fastapi-sample.fastapicloud.dev>
- **Documentation:** [docs/README.md](docs/README.md)
- **Active roadmap:** [docs/engineering-roadmap.md](docs/engineering-roadmap.md)
- **Incident register:** [docs/incidents.md](docs/incidents.md)

FastAPI Cloud is the canonical production runtime. Automatic Vercel Git
deployments are disabled.

## Requirements

- [mise](https://mise.jdx.dev/) — default toolchain manager: `mise install`
  installs the runtimes and tools pinned in `mise.toml` (single source of truth)
- Python 3.13
- [uv](https://docs.astral.sh/uv/)
- [just](https://just.systems/) (available via `mise install just`)
- Node.js 26 for repository tooling (declared in `mise.toml`)
- Docker only for optional local infrastructure

Install repository hooks after cloning:

```bash
mise run hooks
```

## Local development

Install the locked environment and start the API:

```bash
mise run init                 # uv sync --frozen + Git hooks
cp .env.example .env.local    # then fill in the POSTGRES_* values
just db-upgrade               # apply the Alembic migrations
uv run fastapi dev --port 8080
```

A dev container with the same setup is defined in `.devcontainer/`.

Use the complete ASGI entrypoint when testing lifespan, MCP or A2A resources:

```bash
uv run uvicorn server_all:app --reload --host 0.0.0.0 --port 8080
```

Useful local endpoints:

- API docs: <http://127.0.0.1:8080/docs>
- OpenAPI: <http://127.0.0.1:8080/openapi.json>
- health: <http://127.0.0.1:8080/health>
- metrics: <http://127.0.0.1:8080/metrics>
- MCP: <http://127.0.0.1:8080/mcp>

Current entry points and dashboards are documented in
[docs/entrypoints-and-dashboards.md](docs/entrypoints-and-dashboards.md).

### Compose files

- `compose.yml` — primary Compose file for the TrueNAS runtime, described in
  [FastAPI Sample on TrueNAS](#fastapi-sample-on-truenas). Compose loads it by
  default in this directory.
- `docker-compose.yaml` — local development stack (`api`, `db`, `redis`) and
  the production-like image (profile `prod`). Always select it explicitly:

```bash
docker compose -f docker-compose.yaml up
docker compose -f docker-compose.yaml up fastapi-sample
```

`build.sh` and the Makefile Compose targets already pass
`-f docker-compose.yaml`.

## Local task runners

`justfile` is the preferred local-first frontend for routine development and
quality commands, while the existing `Makefile` continues to support legacy
Docker/Sphinx and specialist targets. **Both are retained; removing the
Makefile requires a separate migration decision.**

```bash
mise install just
just --list
just sync
just dev
just test-pfsense
just secrets
just secrets-staged
just fix
just quality
just publish-check
```

`just publish-check` runs the local publication proof; it does **not** publish,
push, deploy or trigger GitHub Actions. For legacy commands continue using
`make <target>`, or use `just make-help`, `just docs`, `just docker-build`,
`just docker-up`, or `just legacy <target>`; those recipes delegate to the
existing `Makefile` rather than duplicating its implementation. `just lint`,
`just format-check`, and `just format` are convenience commands, not a
replacement for the canonical quality gate.

## Secret detection

[Betterleaks](https://github.com/betterleaks/betterleaks) v1.9.0 replaces
Gitleaks in the pre-commit hooks. The `just secrets` recipe scans the local
working tree, and `just secrets-staged` scans staged Git additions. Run
`mise install betterleaks` for the pinned `betterleaks` CLI, or `brew bundle`
to install the versioned Betterleaks v1 cask (binary: `betterleaks-v1`).
The Just recipes prefer the versioned v1 binary when present and fall back to
`betterleaks` from mise. `make just-secrets` delegates to `just secrets`;
the historical Makefile remains available.

MegaLinter already runs `REPOSITORY_BETTERLEAKS` with errors enabled.
The legacy `.gitleaks.toml` and `.gitleaksignore` files are **intentionally
retained**: Betterleaks v1 accepts their rules and existing finding
exclusions. Do not discard or broadly regenerate these exceptions during the
scanner migration. Credential validation/network requests remain off by default.

## Validation

Run focused tests first, then converge the repository quality gate:

```bash
uv run --no-sync pytest -q tests/unit/<relevant-test>.py

bash scripts/agent-quality-gate.sh --fix
bash scripts/agent-quality-gate.sh
```

Before publication, use the canonical clean-tree proof:

```bash
bash scripts/agent-publish.sh
```

The agent gate selects the smallest safe dependency scope:

- `none` for documentation-only changes;
- `quality` for repository/CI contracts;
- `full` for application, runtime, dependency-backed test or unknown changes.

During the explicit no-GitHub-Actions/no-credit mode, local validation is the
merge evidence. Do not dispatch remote workflows merely to replace a missing
local proof.

## Runtime and diagnostics

Health evidence intentionally separates:

1. DNS/TCP/TLS transport;
2. HTTP/API application acceptance;
3. authentication/authorization;
4. workload state;
5. optional provider/telemetry evidence.

Do not infer a global outage from one missing layer.

Start with:

- [documentation index](docs/README.md)
- [incident register](docs/incidents.md)
- [platform diagnostics model](docs/platform-service-diagnostics-model.md)
- [local runtime dependency diagnostic](docs/local-runtime-dependency-report.md)
- [pfSense 502 recovery](docs/pfsense-webconfigurator-recovery.md)
- [Cloudflare/Sentry diagnostics](docs/cloudflare-sentry-runtime-diagnostics.md)

## Observability and integrations

Detailed setup belongs in focused references rather than this README:

- MCP/A2A: [docs/mcp-integrations.md](docs/mcp-integrations.md)
- Cloudflare/Sentry:
  [docs/cloudflare-sentry-runtime-diagnostics.md](docs/cloudflare-sentry-runtime-diagnostics.md)
- health environment:
  [docs/health-monitoring-environment.md](docs/health-monitoring-environment.md)
- public ingress:
  [docs/truenas-public-ingress.md](docs/truenas-public-ingress.md)
- Kubernetes hardening:
  [docs/kubernetes-zero-trust-hardening.md](docs/kubernetes-zero-trust-hardening.md)

Observability integrations are optional. Missing Datadog, Sentry, Logfire,
Cloudflare or Prometheus evidence must not become an application liveness
dependency unless explicitly designed as such.

## Secrets and local configuration

Never commit credentials, tokens, DSNs or decrypted environment files.

Repository agents must not edit `.env`, `.env.local` or `.env.secrets`
unless explicitly requested. Keep SOPS/decrypted material outside commits and
follow the repository policy in [AGENTS.md](AGENTS.md).

## Deployment

FastAPI Cloud is the supported production target. Release/deployment follow-up is
tracked in the [engineering roadmap](docs/engineering-roadmap.md).

Vercel is currently disabled for Git deployments because the Python dependency
graph is not an appropriate Vercel deployment target. The remaining project-side
Git connection is tracked as a roadmap item.

The TrueNAS homelab staging runtime is documented in
[FastAPI Sample on TrueNAS](#fastapi-sample-on-truenas).

## Documentation policy

The root README starts with the quick start above. Its last section,
[FastAPI Sample on TrueNAS](#fastapi-sample-on-truenas), is the TrueNAS
runbook kept in this repository by owner decision (2026-10-30) together with
`compose.yml`; `nabla-compose` consumes both through its `apps/fastapi-sample`
submodule. Do not add
other operational archives here.

- open work → [engineering roadmap](docs/engineering-roadmap.md)
- dated failures → [incident register](docs/incidents.md)
- reusable commands → focused runbooks under `docs/`
- stable architecture/security rules → focused reference documents

Historical GitLab/KrakenD/DefectDojo/demo procedures removed from this README
remain available through Git history if needed; they are not current operational
sources of truth.

## FastAPI Sample on TrueNAS

> Imported on 2026-10-30 from `nabla-compose/apps/sample/README.md`, removed
> on 2026-10-31. The repository-root `compose.yml` is the single Compose file
> for this runtime; `nabla-compose` deploys it from its `apps/fastapi-sample`
> submodule. Unless stated otherwise, relative paths (`apps/...`,
> `scripts/truenas/...`, `scripts/security/...`, `scripts/ingress/...`) and
> commands below refer to a `nabla-compose` checkout on TrueNAS, not to this
> repository.

### Qwen via LiteLLM TrueNAS and workstation

TrueNAS staging uses `DEFAULT_CHAT_MODEL=fastapi-qwen` and the LAN
TrueNAS LiteLLM proxy. The proxy forwards to the workstation's existing
`qwen` route with distinct virtual keys and conservative spend caps.
See [the canonical provisioning and acceptance runbook](https://github.com/AlbanAndrieu/nabla-compose/blob/master/docs/runbooks/fastapi-sample-litellm.md).
Do not enable this new route or redeploy LiteLLM before its scoped secrets
are provisioned from Vaultwarden; production FastAPI Cloud is out of scope.

`apps/fastapi-sample/compose.yml` runs the `fastapi-sample` repository locally on TrueNAS while keeping runtime secrets outside Git.

### Prerequisites

- Initialize the repository submodule used as the Docker build context:

  ```bash
  git submodule update --init --recursive fastapi-sample
  ```

- Bootstrap the shared backend network once if it does not already exist, and verify the Traefik network created by the TrueNAS Traefik app:

  ```bash
  docker network inspect intranet >/dev/null 2>&1 || \
    docker network create --driver bridge --subnet 172.16.55.0/24 intranet
  docker network inspect traefik_network >/dev/null
  ```

  `intranet` is the shared backend/service-discovery network used by multiple independent Compose projects. Keep it separate from `traefik_network`, which is the ingress/proxy network. The current production network uses `172.16.55.0/24`; do not recreate it with a different subnet without reviewing every static address and TrueNAS source-allowlist dependency.

- Deploy Redis from `apps/redis/compose.yml` (or another Redis service attached to `intranet` with the DNS alias `redis`) before enabling the optional Redis integration.

### TrueNAS configuration dataset

FastAPI Sample is currently treated as stateless. It does **not** need a dedicated application-data volume. Redis already persists its own data in `/mnt/cpool/redis`.

The canonical runtime materialization is now root-owned outside the repository:

```text
/mnt/cpool/secrets/runtime/fastapisample/.env
/mnt/cpool/secrets/runtime/fastapisample/.env.secrets
```

During the migration pilot, `/mnt/cpool/sample/.env` and
`/mnt/cpool/sample/.env.secrets` remain rollback/staging sources only. Do not
delete or replace them until runtime and reboot acceptance are complete. When a
legacy source changes deliberately, refresh only Sample's canonical copy with:

```bash
sudo bash scripts/truenas/bootstrap-repository-env-files.sh --restage sample
sudo bash scripts/truenas/bootstrap-repository-env-files.sh --check sample
```

After `--finalize sample`, the legacy paths become compatibility symlinks to
the root-only canonical files. Because `/mnt/cpool/secrets` is intentionally
not traversable by the unprivileged operator, a plain `readlink -f` may print
nothing even when the link is valid. Verify it as root:

```bash
sudo readlink -e /mnt/cpool/sample/.env
sudo readlink -e /mnt/cpool/sample/.env.secrets
sudo bash scripts/truenas/bootstrap-repository-env-files.sh --check sample
```

Do not commit either legacy or canonical materialization.

Example Redis configuration in the canonical `.env.secrets`:

```dotenv
REDIS_URL=redis://:REPLACE_WITH_REDIS_PASSWORD@redis:6379/0 # gitleaks:allow placeholder
```

There is deliberately no Compose `depends_on` from FastAPI Sample to Redis because they are separate Compose projects. Service discovery is provided by the shared external `intranet` network.

#### PostgreSQL policy for TrueNAS staging

The TrueNAS/homelab runtime should use the always-on shared PostgreSQL service on
`172.17.0.24:5432`. The `x-nabla` dependency is declarative because PostgreSQL
and FastAPI Sample are separate TrueNAS/Compose applications; it is used for
lifecycle ordering and readiness planning, not Docker Compose `depends_on`.

Do not keep two meanings under the same `POSTGRES_USER` key. The historical
`.env` currently mixed a local PostgreSQL identity with a Supabase pooler
identity. Keep local runtime settings under `POSTGRES_*` and move Supabase
database/pooler identity to explicit `SUPABASE_*` names in FastAPI Sample before
the final secret-contract migration.

The target end state is a dedicated least-privilege Sample database and role on
the shared PostgreSQL service rather than the `postgres` superuser:

```dotenv
POSTGRES_HOST=172.17.0.24
POSTGRES_PORT=5432
POSTGRES_DB=fastapisample
POSTGRES_USER=fastapisample
```

The dedicated `fastapisample` role must be LOGIN-only, must not be SUPERUSER,
CREATEDB, CREATEROLE or REPLICATION, and should own only the `fastapisample` database
(and its application schema/objects). Its password belongs in
`/mnt/cpool/secrets/runtime/fastapisample/.env.secrets`; never put it in tracked
Compose or documentation.

Before switching these values, provision the role and database from the
`nabla-compose` checkout with
`sudo bash scripts/truenas/bootstrap-app-postgres.sh --check|--apply sample`
(shared-PostgreSQL pattern), copy the application tables out of the `postgres`
database, then prove authentication as the `fastapisample` role. Until that bootstrap and application migration are accepted,
the currently staged Supabase-backed values are compatibility state only and
must not be mistaken for the local PostgreSQL target.

Supabase database/pooler settings must use explicit `SUPABASE_*` variables;
do not overload local `POSTGRES_*` with the Supabase pooler identity.

### Diagnostic post-reboot sans dépendance à FastAPI

Depuis le checkout `nabla-compose` sur TrueNAS :

```bash
just truenas-fastapi-check
# ou
python3 scripts/truenas/diagnose-fastapi-integrations.py --json
```

Cet orchestrateur **lecture seule** vérifie d'abord Docker, TCP PostgreSQL
(:5432), Redis (:6379), Prometheus (:9090), son endpoint `/-/ready`, puis
FastAPI (:8091). Les sockets ne prouvent ni authentification DB ni applicatif.
Lorsque FastAPI répond, il lance
`fastapi-sample/scripts/diagnose-local-runtime-dependencies.py` sur l'état
`/api/health-board` existant (TrueNAS, pfSense, Cloudflare, Gatus,
Prometheus, Sentry, Pyroscope, PostgreSQL, Redis).

Le diagnostic conserve la distinction entre **panne critique**, **télémétrie
incomplète** et **erreur d'authentification**. Les checks ne redémarrent aucun
service, ne lisent pas les secrets Docker et ne génèrent pas de fan-out
additionnel vers pfSense. Un rapport JSON compact peut être conservé pour
les incidents après redémarrage.

Code retour : `0` = aucun échec critique (des warnings restent possibles),
`1` = au moins un échec critique, `2` = arguments invalides.
Pour diagnostiquer une instance non standard, utiliser `--host`,
`--fastapi-url` ou `--fastapi-script`.

### Homelab runtime probes

The TrueNAS Compose deployment intentionally enables the internal observer path:

```yaml
FASTAPI_RUNTIME_MODE: homelab
SICKZ_INTERNAL_NETWORK: "true"
HOMELAB_INTERNAL_PROBES_ENABLED: "true"
PFSENSE_SECURITY_PATH_MODE: out_of_band
PYROSCOPE_SERVER_ADDRESS: http://172.17.0.24:4040
```

Keep these values aligned. `SICKZ_INTERNAL_NETWORK` describes the
runtime/network posture, while `HOMELAB_INTERNAL_PROBES_ENABLED` independently
enables the LAN service probes. `PFSENSE_SECURITY_PATH_MODE=out_of_band` is
required for this TrueNAS runtime because `home.albandrieu.com` is pinned to
pfSense LAN `172.17.0.1`; the security observer therefore does not share the
public WAN control path it diagnoses. Pyroscope must use the TrueNAS LAN
endpoint rather than `localhost:4040`, because `localhost` inside the FastAPI
container refers to FastAPI itself.

The health observer is deliberately local-first on the homelab runtime:

- when a catalog service has `external: false`, FastAPI does not schedule a public HTTPS probe for that service; if `internalHost` and `internalPort` exist, the LAN target is probed instead;
- when `external: true`, the public and LAN targets are probed independently; a failed public endpoint with a healthy LAN target is reported as degraded/warning rather than as a locally failed service;
- a stale `tunnelUrl` never overrides `external: false`.

Garage WebUI is the regression example: `external=false`,
`internalHost=172.17.0.24`, `internalPort=3909`, and
`internalSecure=false`.

After a revision containing `nabla.api.pfsense_auth_smoke` is deployed,
`update-fastapi-sample.sh` also validates the posture/security least-privilege
matrix from inside the TrueNAS container using the LAN-pinned hostname
`https://home.albandrieu.com:10443`. This check is intentionally non-blocking:
invalid pfSense observer credentials produce a warning but must not fail the
FastAPI deployment, TrueNAS health, or homelab probe visualization. The smoke
stops at the first HTTP 401 to avoid feeding pfSense Login Protection.

After deployment, verify the effective runtime without printing unrelated secrets:

```bash
docker exec fastapi-sample env | \
  grep -E '^(FASTAPI_RUNTIME_MODE|SICKZ_INTERNAL_NETWORK|HOMELAB_INTERNAL_PROBES_ENABLED|PFSENSE_SECURITY_PATH_MODE|PYROSCOPE_SERVER_ADDRESS|SENTRY_ENABLED)='
```

For self-hosted Sentry, keep the project DSN in `/mnt/cpool/secrets/runtime/fastapisample/.env.secrets`. The local Nginx ingress is cleartext HTTP on `172.17.0.24:9005`; TLS, when desired for browser access, terminates on the external/internal reverse proxy rather than that host port.

### CrowdSec blocked IPs (OWNER, TrueNAS runtime only)

`GET /api/homelab/crowdsec/decisions` lists local CrowdSec decisions
(`crowdsec` and `cscli` origins, not the community blocklist) for the owner, with
honeypot scenarios first. It reads the LAN LAPI with a dedicated bouncer key,
which can only read decisions; FastAPI Cloud answers `not_observed`.

```dotenv
CROWDSEC_LAPI_URL=http://172.17.0.24:8084   # default; private addresses only
CROWDSEC_OBSERVER_LAPI_KEY=<secret, Vaultwarden nabla/prod/fastapisample>
```

### Prometheus / core health metrics

FastAPI Sample can optionally enrich the service-first health board from the
existing Prometheus recording-rule contract without exposing arbitrary PromQL.

The reviewed non-secret LAN endpoint is now explicit in
`apps/fastapi-sample/compose.yml`:

```dotenv
HOMELAB_PROMETHEUS_URL=http://172.17.0.24:9090
HOMELAB_PROMETHEUS_TIMEOUT_SECONDS=1.5
```

Compose values override stale copies in the runtime env files. Operators may
override the defaults deliberately through the matching Compose interpolation
variables when testing another trusted Prometheus endpoint.

The application only reads the fixed `nabla:*` recording rules maintained in
`apps/prometheus/rules/nabla-core.rules.yml`. The current summary covers
TrueNAS CPU/memory capacity plus TrueNAS, cAdvisor, pfSense and Prometheus
telemetry availability.

Prometheus telemetry is diagnostic evidence, not the authoritative service
outcome. If Prometheus or an exporter is unavailable, FastAPI Sample must report
telemetry as unavailable/degraded without marking the underlying service or
platform down.

Keep this endpoint on the trusted LAN. Do not publish Prometheus merely to make
the FastAPI Cloud health board richer.

`scripts/truenas/update-fastapi-sample.sh` performs a non-blocking
Prometheus/Gatus observer contract check after deployment. It requires a
successful instant query returning `nabla:telemetry:gatus_up` and/or
`nabla:service:synthetic_probe_success` samples. Until that acceptance is
observed on TrueNAS, FastAPI keeps Gatus-derived service evidence shadow-only.

### Supabase

If by “Sybase” you mean **Supabase**, no local Supabase stack is currently defined in `nabla-compose`. FastAPI Sample can consume an existing Supabase project through the canonical `/mnt/cpool/secrets/runtime/fastapisample/.env.secrets` file, for example:

```dotenv
SUPABASE_URL=https://PROJECT_REF.supabase.co
SUPABASE_SERVICE_ROLE_KEY=REPLACE_WITH_SERVICE_ROLE_KEY
SUPABASE_PUBLISHABLE_KEY=REPLACE_WITH_PUBLISHABLE_KEY
```

Optional PostgreSQL/Supavisor settings (`POSTGRES_*`, `SUPABASE_PROJECT_REF`, `SUPABASE_POOLER_REGION`) can also be supplied when direct database access is required. Do not add a local database container only to satisfy optional health checks.

### Update the TrueNAS deployment on port 8091

The canonical runtime refresh is now automated:

```bash
cd /mnt/cpool/compose/nabla-compose
bash scripts/truenas/update-fastapi-sample.sh
```

By default the helper fetches the **current `origin/master` of the
`fastapi-sample` submodule** and resolves its package version. A moving source
ref such as `master` is always built from the resolved commit in
`FASTAPI_SAMPLE_DEPLOY_MODE=auto`; the helper must not silently substitute an
older package-version image that happens to carry the same semantic version.

Immutable release images remain available for explicit version refs such as
`FASTAPI_SAMPLE_REF=1.20.18` (or when
`FASTAPI_SAMPLE_RELEASE_IMAGE` is explicitly supplied):

```text
ghcr.io/albanandrieu/fastapi-sample:<release-version>
```

For those immutable refs, the helper pulls the release image, retags it as
`fastapi-sample:local`, and skips the expensive local Python dependency
build. TrueNAS still owns the Custom App/container lifecycle.

This matters because semantic-release changes `pyproject.toml` for every
version. The Dockerfile copies that file before `uv sync`, so a local release
build can invalidate the dependency layer even when `uv.lock` did not change.
The release image is built once in GitHub Actions with the shared BuildKit/GHA
cache instead of repeating that work on the TrueNAS host.

The helper then validates/prepares the `sample-observer` network, reconciles
the TrueNAS observer allowlist, replaces the old container, performs
`app.update sample` + `app.redeploy sample`, and proves `/health`,
`/v2/version` and TrueNAS WebSocket observer access.

Use a stable release explicitly for the fastest reproducible deployment:

```bash
FASTAPI_SAMPLE_REF=1.13.10 \
  bash scripts/truenas/update-fastapi-sample.sh
```

Deployment modes:

```bash
# Default: release image first, local build fallback.
FASTAPI_SAMPLE_DEPLOY_MODE=auto \
  bash scripts/truenas/update-fastapi-sample.sh

# Require the immutable release image; fail instead of compiling locally.
FASTAPI_SAMPLE_DEPLOY_MODE=pull \
FASTAPI_SAMPLE_REF=1.13.10 \
  bash scripts/truenas/update-fastapi-sample.sh

# Force a local source build, useful for an unreleased branch.
FASTAPI_SAMPLE_DEPLOY_MODE=build \
FASTAPI_SAMPLE_REF=<branch-or-ref> \
  bash scripts/truenas/update-fastapi-sample.sh

# Refresh Python/Debian base images deliberately; omitted during hot iteration.
FASTAPI_SAMPLE_DEPLOY_MODE=build \
FASTAPI_SAMPLE_REFRESH_BASE_IMAGES=true \
  bash scripts/truenas/update-fastapi-sample.sh
```

The local fallback intentionally reuses Docker/BuildKit base and dependency
caches by default. Base-image refreshes belong in reviewed/scheduled security
maintenance rather than every edit/redeploy loop.

The script does not commit the parent submodule gitlink. If upstream `master`
is newer than the revision pinned by `nabla-compose`, it prints the runtime
SHA and the still-pinned parent SHA so the promotion can be reviewed in Git.

The `fastapi-sample` source is a Git submodule. The parent repository pins the
exact tested revision; do not advance the submodule locally without also
updating the parent gitlink.

From the canonical TrueNAS checkout:

```bash
cd /mnt/cpool/compose/nabla-compose

git fetch origin
git switch master
git pull --ff-only origin master

git submodule sync --recursive
git submodule update --init --recursive fastapi-sample

printf 'nabla-compose: '
git rev-parse --short HEAD
printf 'fastapi-sample pinned: '
git -C fastapi-sample rev-parse --short HEAD
```

For a runtime refresh, prefer `scripts/truenas/update-fastapi-sample.sh`.
It deliberately fetches the current FastAPI Sample `origin/master`, reports
the deployed SHA, and separately reports the parent gitlink when the runtime
revision is newer than the reviewed submodule pin.

The previous design pinned `172.16.55.9` directly on the shared
`intranet` network. Runtime evidence proved that address was not reserved:
while FastAPI Sample was stopped, Docker assigned `172.16.55.9` to Langflow.
A second attempt with a Compose-managed `172.16.56.0/28` also failed because
that small subnet overlapped a broader Docker/TrueNAS address pool even though
no network used the exact same CIDR.

The repository therefore keeps `sample-observer` external to Compose and
prepares it explicitly after checking **CIDR overlap**, not string equality:

```bash
cd /mnt/cpool/compose/nabla-compose
sudo bash scripts/truenas/prepare-sample-observer-network.sh
```

The helper:

- versions the observer-IPAM contract; the current contract is `v2`;
- inspects every Docker network subnet;
- inspects non-default IPv4 host routes so VPN/LAN ranges are not shadowed;
- chooses the first free reviewed private `/28`;
- creates `sample-observer` with an `ip_range` containing six usable
  addresses;
- reserves the nested range's first address (`.8`) plus `.10-.14` with
  Docker `aux-address`, leaving exactly one allocatable container address
  (`.9`); runtime proved Docker can allocate the nested range's first address,
  so it must be reserved explicitly;
- labels the network with `com.nabla.observer-ip=<reserved address>`.

FastAPI Sample does not hard-code that IP. Because it is the only allocatable
address on the dedicated network, Docker reuses it across recreates. The
container remains attached to `intranet` for shared-service DNS and to
`traefik_network` for ingress. `gw_priority: 1` on `sample-observer`
makes the dedicated observer bridge the preferred default route.

If an older `sample-observer` was created before contract `v2`, remove the
failed FastAPI Sample container first and recreate the network explicitly:

```bash
docker rm -f fastapi-sample 2>/dev/null || true

sudo bash scripts/truenas/prepare-sample-observer-network.sh --recreate
```

The helper refuses `--recreate` while any container remains attached.

Inspect the selected non-secret network contract at any time:

```bash
docker network inspect sample-observer |
jq '.[0] | {
  subnet: .IPAM.Config[0].Subnet,
  ip_range: .IPAM.Config[0].IPRange,
  gateway: .IPAM.Config[0].Gateway,
  observer_ip: .Labels["com.nabla.observer-ip"]
}'
```

#### Reconcile the TrueNAS source allowlist

Do not retain either historical observer address:

```text
172.16.55.9/32   shared intranet pool; observed owned by Langflow
172.16.56.9/32   failed candidate; its subnet overlaps another address space
```

Use the repository helper. Its default mode is read-only:

```bash
sudo bash scripts/security/reconcile-truenas-observer-allowlist.sh --check
```

It preserves unrelated allowlist entries, removes only the obsolete Sample
observer /32 values above, and derives the desired replacement from the
`sample-observer` network label.

Apply explicitly:

```bash
sudo bash scripts/security/reconcile-truenas-observer-allowlist.sh --apply
```

Re-read both the persisted and active values:

```bash
printf '%s\n' '=== persisted ==='
midclt call system.general.config |
jq '.ui_allowlist'

printf '%s\n' '=== active runtime ==='
midclt call system.general.get_ui_allowlist |
jq .
```

TrueNAS intentionally applies `ui_allowlist` only when its HTTP service is
restarted. The apply helper therefore uses a rollback timeout, schedules the UI
restart, waits until the in-memory allowlist matches the desired /32, and only
then calls `system.general.checkin`. A persisted-only match is not sufficient
evidence that `/api/current` will accept the observer WebSocket.

Remove a failed Sample container from previous network attempts. Do **not**
delete or recreate the shared `intranet` network:

```bash
docker rm -f fastapi-sample 2>/dev/null || true
```

Reconcile the TrueNAS Custom App and redeploy:

```bash
sudo midclt call -j app.update sample \
'{
  "custom_compose_config": {
    "include": [
      "/mnt/cpool/compose/nabla-compose/apps/fastapi-sample/compose.yml"
    ]
  }
}'

sudo midclt call -j app.redeploy sample
```

After the container is running, prove that Docker assigned the network-reserved
address and that TrueNAS accepts the source:

```bash
docker inspect fastapi-sample |
jq '.[0].NetworkSettings.Networks["sample-observer"] | {
  ip: .IPAddress,
  gateway: .Gateway
}'

bash scripts/security/verify-truenas-observer-access.sh
```

Then prove the replacement container, health endpoint and effective version:

```bash
docker inspect fastapi-sample |
jq '.[0] | {
  image: .Config.Image,
  image_id: .Image,
  status: .State.Status,
  health: (.State.Health.Status // "none")
}'

curl -fsS --retry 15 --retry-delay 2 --retry-connrefused \
  http://127.0.0.1:8091/health |
jq .

curl -fsS --retry 5 --retry-delay 1 \
  http://127.0.0.1:8091/v2/version |
jq .
```

If `app.query` does not contain the expected `sample` application, stop
before running `app.update` and inspect the actual application id:

```bash
midclt call app.query |
jq -r '.[] | [.id, .state] | @tsv' |
grep -E '(^|[[:space:]])(sample|fastapi)'
```

Do not run a second `docker compose up` project alongside the TrueNAS Custom
App. Build the image from the repository, then let TrueNAS own the container
lifecycle.

### Validate and deploy

Validate the manifests without expanding runtime secrets:

```bash
docker compose --project-directory apps/redis -f apps/redis/compose.yml config --quiet --no-interpolate --no-env-resolution
docker compose --project-directory apps/fastapi-sample -f apps/fastapi-sample/compose.yml config --quiet --no-interpolate --no-env-resolution
```

Avoid pasting the output of a fully interpolated `docker compose config` command into tickets or chats because it can expand values from local environment files.

Then deploy from the repository root:

```bash
docker compose -f apps/fastapi-sample/compose.yml up -d --build
```

The local host port defaults to `8091`, mapped to container port `8080`:

```bash
curl -fsS http://127.0.0.1:8091/health
```

The host-side port is `8091`; container port `8080` is internal to the
mapping. A listener on host `:8080` does **not** conflict with
`8091:8080`.

The former internal Traefik route `https://sample.int.albandrieu.com` was
removed in `nabla-compose` (`apps/sample/compose.yml`) and answers 404 since
(checked 16/12/2026); use `http://172.17.0.24:8091` from the LAN. The ingress
notes below are kept as history until the `diagnose-homelab-dns.py` defaults
drop that hostname (see `docs/runbooks/cloud-probe-evidence-coverage.md`).

The protected public route is `https://fastapi-sample.albandrieu.com`.

#### Ingress ownership

Keep the LAN and public ingress paths separate:

```text
LAN workstation
      |
      v
Pi-hole DNS
sample.int.albandrieu.com -> 172.17.0.24
      |
      v
Traefik :443
      |
      v
fastapi-sample:8080
```

```text
Internet
  |
  v
Cloudflare Access
  |
  v
Cloudflare Tunnel
  |
  v
http://172.17.0.24:8091
  |
  v
fastapi-sample:8080
```

For the Cloudflare Tunnel published application, use:

- public hostname: `fastapi-sample.albandrieu.com`;
- service type: `HTTP`;
- service URL: `http://172.17.0.24:8091`.

The public Tunnel path deliberately bypasses pfSense HAProxy and Traefik.
Cloudflare Tunnel establishes the origin connection outbound from the
`cloudflared` connector, so there is no reason to publish the sample through
the WAN HAProxy path as well.

The account uses a Default-Deny Cloudflare Access posture. Therefore the
hostname also needs a matching self-hosted Access application with at least
one effective policy. A Tunnel route alone is not enough: without an Access
application/policy, Cloudflare correctly blocks the request before it reaches
the origin.

Do not add AutoXpose labels to FastAPI Sample. AutoXpose may keep its persisted
Nginx Proxy Manager provider for other services, but it is not an owner of
either Sample hostname:

- `sample.int.albandrieu.com` -> Pi-hole / Traefik;
- `fastapi-sample.albandrieu.com` -> Cloudflare Tunnel / Access.

#### TLS / Access acceptance

Run the read-only acceptance check from TrueNAS or from a LAN workstation:

```bash
bash scripts/ingress/verify-sample-exposure.sh
```

The TrueNAS deployment sets `FASTAPI_RUNTIME_MODE=homelab`, so the API landing
page identifies this runtime as **TrueNAS homelab production** rather than a
local workstation. This mode is distinct from FastAPI Cloud production and is
intended to use trusted LAN paths for TrueNAS, pfSense and Prometheus observers.

The Compose service also applies container-local split DNS for the appliance
hostnames:

```text
truenas.albandrieu.com -> 172.17.0.24
home.albandrieu.com    -> 172.17.0.1
```

This keeps the existing TLS hostnames and certificate verification while
bypassing public/WAN DNS routing from the internal observer. Keep
`TRUENAS_API_VERIFY_SSL=true` and `PFSENSE_API_VERIFY_SSL=true` when the
appliance certificates validate those hostnames. Do not replace this with
`verify=false` merely to use a private IP.

#### TrueNAS WebSocket source allowlist

TrueNAS 26.0.0-BETA.2 applies `system.general.ui_allowlist` to API/UI
WebSocket source addresses **before API-key authentication**. A successful
`GET /api/versions` therefore proves HTTPS reachability only; it does not prove
that `/api/current` is permitted.

For the Docker-hosted observer, TrueNAS sees the FastAPI container address from
the dedicated `sample-observer` bridge, not the TrueNAS LAN address and not
the dynamically allocated shared-`intranet` address. A policy close such as:

```text
WebSocket connection closed with code=1008
You are not allowed to access this resource
```

is a source-address allowlist denial, not an `APPS_READ` RBAC failure.

FastAPI's base TrueNAS inventory needs `APPS_READ`. The health board also
uses read-only `vm.query` to observe the three Talos VM runtime states, which
requires `VM_READ` on TrueNAS 26. This extra role does not grant VM mutation.
If `VM_READ` is absent, TrueNAS/application observation remains valid but the
Talos row must stay **unknown** rather than being inferred from Cloudflare,
Docker Apps, or a public endpoint.

The live 2026-09-06 recovery proved the sequence:

```text
/api/versions over HTTPS                         -> HTTP 200
native BETA.2 midclt as fastapi_observer         -> system.version + app.query succeed
FastAPI container before ui_allowlist change     -> WebSocket denied
allow dedicated observer IP /32                  -> system.version + app.query = 86
system.general.checkin                           -> change persisted
```

Run the read-only preflight after every recreate/network change:

```bash
scripts/security/verify-truenas-observer-access.sh
```

Do not allow an entire Docker subnet merely to make this observer work.
`prepare-sample-observer-network.sh` selects a non-overlapping reviewed
`/28`, reserves every allocatable address except one and records that single
observer address in the `com.nabla.observer-ip` network label. The current
runtime contract selected `10.254.255.9/32`; the verification/reconciliation
helpers derive the address from the network label rather than hard-coding it.
The historical `172.16.55.9/32` and failed `172.16.56.9/32` entries remain
forbidden because those addresses were not safe durable observer identities.

The canonical runtime credentials are:

```dotenv
TRUENAS_API_USERNAME=fastapi_observer
TRUENAS_API_KEY=<dedicated user-linked API key>
```

FastAPI Sample #223 made this boundary strict: the application accepts only
`TRUENAS_API_USERNAME` + `TRUENAS_API_KEY`. It does **not** fall back to
`TRUENAS_USERNAME`, `TRUENAS_USER`, `TRUENAS_MCP_API_KEY` or any
`TRUENAS_INFRA_*` variable. Remove stale aliases anyway so runtime
configuration remains unambiguous, but they can no longer silently become the
active FastAPI credential.

Use the restricted identity first on the TrueNAS-local runtime:

```dotenv
TRUENAS_API_USERNAME=fastapi_observer
```

Keep FastAPI Cloud temporarily on `TRUENAS_API_USERNAME=albandrieu` only as
the comparison baseline. After the local redeploy, prove the effective
identity, source allowlist, TLS and required read calls:

```bash
sudo bash scripts/security/verify-truenas-observer-access.sh --local
```

Then compare the local restricted observer with the FastAPI Cloud baseline:

```bash
sudo bash scripts/security/verify-truenas-observer-access.sh --compare-cloud
```

The comparison requires both runtimes to expose a fresh reachable TrueNAS
snapshot, the same FastAPI catalog revision and the exact same TrueNAS
application IDs. Application-state differences are reported as timing drift
because the two snapshots are not atomic.

The current FastAPI TrueNAS adapter only needs `system.version` and
`app.query`; the local gate additionally calls `auth.me` to prove which
identity and RBAC roles are effective. TrueNAS 26 documents `app.query` as
requiring `APPS_READ`. Prefer an identity limited to the smallest set that
satisfies these calls. `READONLY_ADMIN` is still substantially safer than an
administrator identity but is broader than the target `APPS_READ` scope.

Do not switch FastAPI Cloud to `fastapi_observer` until the local identity
gate and the A/B inventory comparison are green. After the switch, rerun the
FastAPI Cloud production smoke before revoking/removing the old FastAPI use of
the `albandrieu` credential.

For Prometheus, keep the existing LAN-only setting in
`/mnt/cpool/sample/.env`:

```dotenv
HOMELAB_PROMETHEUS_URL=http://172.17.0.24:9090
```

The defaults target the TrueNAS runtime at `172.17.0.24` and validate:

1. direct FastAPI health on `http://172.17.0.24:8091/health`;
2. Pi-hole resolution of `sample.int.albandrieu.com` to `172.17.0.24`;
3. direct Traefik routing/TLS for the internal hostname;
4. public Cloudflare DNS and edge TLS;
5. Cloudflare Access enforcement.

Without a Cloudflare Access service token, a redirect/challenge from Access is
the expected public result. To prove the full Tunnel path through Access, set
both service-token variables:

```bash
CF_ACCESS_CLIENT_ID='...' \
CF_ACCESS_CLIENT_SECRET='...' \
  bash scripts/ingress/verify-sample-exposure.sh
```

The script then sends the standard Cloudflare Access service-token headers and
requires `https://fastapi-sample.albandrieu.com/health` to return successfully.

A workstation-local FastAPI process listening on `0.0.0.0:8080` is a
different runtime. To test it deliberately, override only the direct health
probe:

```bash
LOCAL_HEALTH_URL=http://127.0.0.1:8080/health \
  bash scripts/ingress/verify-sample-exposure.sh
```

### Persistence policy

Do not mount the FastAPI source tree or an application-data directory into the production container unless a future feature introduces real local state. If that happens, create a dedicated TrueNAS dataset for that state and document its ownership, backup and restore policy separately.

### Nabla Service role and runtime-env migration

The TrueNAS-hosted FastAPI Sample is the preferred future **Nabla Service**
API/UI/MCP facade. Reuse this existing App; do not create a second always-on
controller daemon.

This does not make FastAPI part of the minimum boot path. TrueNAS reboot/resume
must remain able to restore the homelab when FastAPI, Redis or Vaultwarden is
down. The current FastAPI TrueNAS credential remains the read-only
`fastapi_observer` identity.

The canonical Compose in this PR now consumes:

```text
/mnt/cpool/secrets/runtime/fastapisample/.env
/mnt/cpool/secrets/runtime/fastapisample/.env.secrets
```

Before changing Compose, inventory and plan the migration without printing
values:

```bash
cd /mnt/cpool/compose/nabla-compose

sudo bash scripts/truenas/inventory-runtime-env-files.sh sample
sudo bash scripts/truenas/bootstrap-repository-env-files.sh --check sample
```

The 2026-09-19 operator staging completed successfully and did not contact
Vaultwarden. To repeat/verify the non-destructive staging:

```bash
sudo bash scripts/truenas/bootstrap-repository-env-files.sh --apply sample
sudo bash scripts/truenas/bootstrap-repository-env-files.sh --check sample
```

Do **not** run `--finalize sample` yet. The Compose path change is now part of
this PR. Fetch/check out the branch, rerun the staging check, then use
`scripts/truenas/update-fastapi-sample.sh`. The updater fails closed if either
canonical file is missing, empty, not `root:root 0600`, or has diverged from
the still-present legacy source. Prove `/health`, the dedicated observer
network, TrueNAS read-only inventory and one controlled reboot before
finalization. Vaultwarden import/rotation is a later transaction; the canonical
runtime files persist independently and are what normal boot consumes.

After that controlled reboot acceptance, finish the duplicate-payload cleanup:

```bash
sudo bash scripts/truenas/bootstrap-repository-env-files.sh --finalize sample
sudo bash scripts/truenas/bootstrap-repository-env-files.sh --check sample

readlink -f /mnt/cpool/sample/.env
readlink -f /mnt/cpool/sample/.env.secrets
```

Both legacy paths should then resolve into
`/mnt/cpool/secrets/runtime/fastapisample/`; the old secret bytes no longer exist as
independently editable files. Keep these compatibility symlinks through one
additional clean restart/reboot observation. Only after repository and runtime
consumer audits show no legacy-path references should the symlinks themselves
be removed.

Before defining Sample's Vaultwarden manifest, inventory **key names only** from
both preserved legacy files so the metadata reflects the real runtime contract:

```bash
python scripts/secrets/list_dotenv_keys.py \
  --app sample --input /mnt/cpool/sample/.env
python scripts/secrets/list_dotenv_keys.py \
  --app sample --input /mnt/cpool/sample/.env.secrets
```

Do not invent Sample fields from documentation; add manifest mappings from this
value-blind inventory, then import the existing values after path normalization
is accepted.

Do not add privileged Nabla Service routes while the same local container is
reachable through `fastapi-sample.albandrieu.com`. Route non-registration/public-path
denial and fail-closed authentication are prerequisites.

#### Converged health-board checks

`/api/health-board` refreshes asynchronously. The first response can therefore
legitimately be `state=pending` with `homelab=null`; do not interpret that
single response as missing TrueNAS/pfSense evidence.

Use the canonical HTTP-only checker, which requires neither SSH nor
`DIAGNOSTICS_ACCESS_KEY`:

```bash
# TrueNAS-hosted runtime
bash scripts/truenas/check-fastapi-health-board.sh

# FastAPI Cloud: public HTTPS only, no cloud SSH required
bash scripts/truenas/check-fastapi-health-board.sh \
  --url https://fastapi-sample.fastapicloud.dev
```

The helper triggers a refresh, polls until `.homelab != null`, then emits the
sanitized TrueNAS API/path stages and pfSense authentication/security evidence.
