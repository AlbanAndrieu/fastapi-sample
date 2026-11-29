# FastAPI Sample → TrueNAS Apprise API → Slack (29 November 2026)

## Contract and safety

Apprise is a **private notification gateway**, not evidence that Slack delivered a message.
The API has `GET /status` and stateless `POST /notify` (body/title/type).
Apprise reads the destination from `APPRISE_STATELESS_URLS`, held **only** by
its TrueNAS environment secrets. FastAPI never receives the Slack webhook URL.

This integration is **off by default** and requires all of:
- `FASTAPI_RUNTIME_MODE=homelab`; no FastAPI Cloud deployment ID
- `FASTAPI_APPRISE_NOTIFY_ENABLED=true`
- `FASTAPI_APPRISE_NOTIFY_URL=http://apprise:8000/notify`
  (or approved fallback `http://172.17.0.24:38080/notify`)
- `FASTAPI_APPRISE_ALERT_SERVICE_IDS` explicit allowlist, e.g.
  `redis,gatus,vaultwarden,fastapi-sample`
- working private Apprise API and reachable Redis L2 state store
- `APPRISE_STATELESS_URLS` configured on the **Apprise** container

No public endpoint, arbitrary URL input, Slack token, or mass notification is
exposed from FastAPI. Only confirmed `fail` from fresh probes/TrueNAS runtime
and subsequent confirmed recovery `ok` trigger messages. `unknown`, `warn`,
`planned`, `disabled`, `retired`, `scheduled`, stale or timed-out
reconciliations are silent. No startup "all healthy" storm.

## TrueNAS secret setup (Vaultwarden, never Git)

In `/mnt/cpool/secrets/runtime/apprise/.env.secrets`:

```dotenv
# Use a NEW rotated webhook, complete 3-segment URL, never commit this.
APPRISE_STATELESS_URLS=slack://tokenA/tokenB/tokenC
```

Restrict to the operator and TrueNAS Docker deployment process (`chmod 0600`),
and restart Apprise to load the file **only after** checking the current app
configuration. The `env_file` is optional at Compose parsing time to avoid
breaking an already running instance; **empty** Apprise destinations do not
prove Slack delivery. A previously shared Slack webhook should be revoked.

In `/mnt/cpool/secrets/runtime/fastapisample/.env.secrets`:

```dotenv
FASTAPI_APPRISE_NOTIFY_ENABLED=true
FASTAPI_APPRISE_ALERT_SERVICE_IDS=redis,gatus,vaultwarden,fastapi-sample
# Optionally, only if Apprise has Basic Auth configured:
# FASTAPI_APPRISE_USERNAME=<private operator ID>
# FASTAPI_APPRISE_PASSWORD=<private password>
```

The **non-secret endpoint** is declared in TrueNAS `apps/sample/compose.yml`.
Keep it out of FastAPI Cloud deployments. Restart FastAPI Sample to load opt-in
settings. Never duplicate `slack://` in FastAPI configuration.

## Smoke tests (read-only by default)

From TrueNAS:

```bash
# 1. Verify app state without making a notification:
midclt call app.query | jq -r '.[] | select(.id == "apprise" or .name == "apprise") | [.id // .name,.state] | @tsv'

# 2. Verify Apprise response and enabled mode, without showing secrets:
curl --max-time 4 -fsS -H 'Accept: application/json' \
  http://172.17.0.24:38080/status \
  | jq '{stateless_enabled, stateful_enabled, degraded, status}'

# 3. Check source secret presence, never print its value:
docker exec apprise sh -c 'if [ -n "${APPRISE_STATELESS_URLS:-}" ]; then echo SLACK_DESTINATION_PRESENT; else echo SLACK_DESTINATION_MISSING; fi'

# 4. Check connectivity from the exact FastAPI container/network:
docker exec fastapi-sample python -m nabla.api.apprise_notifications --check

# 5. ONLY after explicit approval to generate a Slack message:
docker exec fastapi-sample python -m nabla.api.apprise_notifications --send-test
```

`APPRISE_ACCEPTED` means Apprise returned HTTP success, not that Slack
acknowledged or displayed the message. Verify channel delivery in Slack and
inspect Apprise logs without exposing webhook values.

## Automatic alerts: one refresh every five minutes

FastAPI's health-board refresh runs on demand; the browser is not a reliable
unattended scheduler. A separate **opt-in** TrueNAS cron calls the local
`GET /api/health-board?refresh=true` to trigger one cache refresh:

```bash
python3 scripts/truenas/reconcile-fastapi-apprise-alert-cron.py --check
# After tests pass and TrueNAS + Redis + Apprise are configured:
sudo python3 scripts/truenas/reconcile-fastapi-apprise-alert-cron.py --apply
```

The cron sends **no Slack payload**. The successful background health-board
reconciliation calls `notify_snapshot`, with Redis-based per-service state
and a short distributed lock across workers. Up to three events per snapshot,
with a seven-day state TTL; a failed delivery leaves state unchanged so a later
refresh retries. Missing Redis **fails closed**.

Operational limitations:
- Alert delivery is best effort, not a transactional audit/outbox.
- Cron only wakes the observer; it does not guarantee a completed refresh.
- The standalone TrueNAS application must not be exposed via Cloudflare Tunnel.
- Restrict `172.17.0.24:38080` to approved internal clients; Apprise's
  unauthenticated stateless `/notify` can otherwise be abused for spam/SSRF.
- For production stronger isolation, configure server authentication and
  client credentials plus ACLs/mTLS or isolate behind a restricted proxy.
- Do not use this Slack alert mechanism for approvals or incident response
  requiring durable proof.

Upstream:
- https://appriseit.com/api/endpoints/
- https://appriseit.com/api/usage/
- https://github.com/caronc/apprise-api
