"""HTML shell for the GET /api landing page."""

from __future__ import annotations

from html import escape

from nabla.api.ui_assets import asset_url

_PUBLIC_API_URL = "https://fastapi-sample.fastapicloud.dev/api"
_OPEN_GRAPH_IMAGE_URL = f"{_PUBLIC_API_URL}/assets/open-graph.png"
_PAGE_DESCRIPTION = "FastAPI sample application with health diagnostics, search integrations, MCP and homelab observability."


def render_api_root_page(
    *,
    title_suffix: str | None,
    app_version: str,
    runtime_mode: str | None = None,
    is_fastapi_cloud: bool = False,
) -> str:
    """Build the API landing page while CSS and behavior live in static assets."""
    title = escape(title_suffix or "fastapi-sample")
    description = escape(_PAGE_DESCRIPTION)
    mode = runtime_mode or ("fastapi_cloud" if is_fastapi_cloud else "local")
    profiles = {
        "fastapi_cloud": {
            "context": "FastAPI Cloud production",
            "title": "FastAPI Cloud runtime",
            "description": ("External production observer. Shared Redis heartbeats provide cross-replica evidence when available."),
            "instance_label": "Observed instances",
            "replica_label": "FastAPI Cloud replicas",
            "replica_value": "control-plane only",
            "note": ("Observed runtime heartbeats are not the authoritative FastAPI Cloud control-plane replica count."),
            "hero": "FastAPI Cloud",
            "badge": "status-badge--cloud",
        },
        "homelab": {
            "context": "TrueNAS homelab production",
            "title": "TrueNAS homelab runtime",
            "description": ("Trusted-LAN production observer for TrueNAS, pfSense and Prometheus health and platform telemetry."),
            "instance_label": "Observed instances",
            "replica_label": "Observer scope",
            "replica_value": "trusted LAN",
            "note": ("This production runtime observes private homelab dependencies from the trusted LAN without exposing them to a cloud observer."),
            "hero": "TrueNAS homelab",
            "badge": "status-badge--local",
        },
        "cloud_paas": {
            "context": "Cloud/PaaS production",
            "title": "Cloud/PaaS runtime",
            "description": "External cloud/PaaS runtime and outbound egress observation.",
            "instance_label": "Observed instances",
            "replica_label": "Runtime scope",
            "replica_value": "external",
            "note": "Observed application heartbeats are not provider control-plane capacity.",
            "hero": "cloud/PaaS",
            "badge": "status-badge--cloud",
        },
        "local": {
            "context": "Local workstation",
            "title": "Local workstation runtime",
            "description": ("Observed local runtime processes and outbound egress. Shared Redis heartbeats may include sibling workstation processes."),
            "instance_label": "Observed processes",
            "replica_label": "Runtime scope",
            "replica_value": "local process",
            "note": ("Local runtime heartbeats describe this workstation view; they are not a cloud control-plane replica count."),
            "hero": "local workstation",
            "badge": "status-badge--local",
        },
    }
    profile = profiles.get(mode, profiles["local"])
    runtime_context = profile["context"]
    runtime_title = profile["title"]
    runtime_description = profile["description"]
    instance_label = profile["instance_label"]
    replica_label = profile["replica_label"]
    replica_value = profile["replica_value"]
    runtime_note = profile["note"]
    hero_runtime = profile["hero"]
    badge_class = profile["badge"]
    cloud_budget_panel = ""
    if mode == "fastapi_cloud":
        cloud_budget_panel = """
                <section class="runtime-cloud-budget" aria-labelledby="runtime-cloud-budget-title">
                    <div class="runtime-cloud-budget-heading">
                        <h4 id="runtime-cloud-budget-title">FastAPI Cloud · Hobby reference budget</h4>
                        <a href="https://fastapicloud.com/docs/monitoring-and-performance/metrics/" target="_blank" rel="noopener noreferrer">Provider metrics guide</a>
                    </div>
                    <p class="runtime-topology-note">Verify your actual team plan in FastAPI Cloud. These are published Hobby reference allowances, not measurements of your team's consumption. Usage-based billing is not active in the published pricing documentation.</p>
                    <div class="runtime-cloud-budget-grid">
                        <div><span>Compute (planned allowance)</span><strong>180 Nano replica-hours</strong><small>Shared across team apps / billing period</small></div>
                        <div><span>Outbound (planned allowance)</span><strong>5 GB</strong><small>Team-wide / billing period</small></div>
                        <div><span>Builds (planned allowance)</span><strong>500 minutes</strong><small>Team-wide / billing period</small></div>
                    </div>
                    <p id="runtime-cloud-budget-usage" class="runtime-topology-note" role="status">Actual team usage: unavailable · FastAPI Cloud does not publish metered totals in the app API. No quota-exceeded conclusion can be drawn.</p>
                    <div class="runtime-cloud-process">
                        <span class="runtime-topology-label">On-demand process memory / Nano 500 MiB reference</span>
                        <strong id="runtime-cloud-process-rss">Not measured</strong>
                        <p id="runtime-cloud-process-status" class="runtime-topology-note" role="status">OWNER-only, process RSS is a lower bound for the replica's memory. A warning is raised at 80% of the Nano reference. This is not billed usage.</p>
                        <button type="button" id="runtime-cloud-process-refresh">Measure process resources</button>
                    </div>
                </section>
"""
    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>FastAPI Sample · {runtime_context} · {title}</title>
        <meta name="description" content="{description}">
        <link rel="canonical" href="{_PUBLIC_API_URL}">
        <meta property="og:type" content="website">
        <meta property="og:site_name" content="fastapi-sample">
        <meta property="og:title" content="FastAPI sample — {title}">
        <meta property="og:description" content="{description}">
        <meta property="og:url" content="{_PUBLIC_API_URL}">
        <meta property="og:image" content="{_OPEN_GRAPH_IMAGE_URL}">
        <meta property="og:image:width" content="1200">
        <meta property="og:image:height" content="630">
        <meta property="og:image:alt" content="FastAPI sample service overview">
        <meta name="twitter:card" content="summary_large_image">
        <meta name="twitter:title" content="FastAPI sample — {title}">
        <meta name="twitter:description" content="{description}">
        <meta name="twitter:image" content="{_OPEN_GRAPH_IMAGE_URL}">
        <link rel="icon" type="image/x-icon" href="/favicon.ico">
        <link rel="stylesheet" href="{asset_url("api.css")}">
    </head>
    <body>
        <header>
            <nav>
                <a href="/" class="logo">FastAPI Sample · {title}</a>
                <div class="nav-links">
                    <a href="/docs">API Docs</a>
                    <a href="/api/data">API</a>
                    <a href="#health-board">Health</a>
                    <a href="/api/topology">Topology</a>
                    <a href="/api?operator=1">Owner access</a>
                </div>
            </nav>
        </header>
        <main>
            <div class="hero">
                <div class="status-badge {badge_class}">
                    <span class="status-dot" aria-hidden="true"></span>
                    <span>{runtime_context}</span>
                </div>
                <h1>{title}</h1>
                <p class="subtitle">FastAPI runtime · version <strong>{app_version}</strong></p>
                <div class="hero-code">
                    <pre><code><span class="keyword">from</span> <span class="module">fastapi</span> <span class="keyword">import</span> <span class="class">FastAPI</span>

<span class="variable">app</span> = <span class="class">FastAPI</span>()

<span class="decorator">@app.get</span>(<span class="string">"/"</span>)
<span class="keyword">def</span> <span class="function">read_root</span>():
    <span class="keyword">return</span> {{<span class="string">"runtime"</span>: <span class="string">"{hero_runtime}"</span>, <span class="string">"status"</span>: <span class="string">"ready"</span>}}</code></pre>
                </div>
            </div>

            <section class="health-board" id="health-board" aria-labelledby="health-board-title">
                <div class="health-board-heading-row">
                    <div>
                        <h2 class="health-board-title" id="health-board-title">Homelab service health</h2>
                        <p class="health-board-meta">Service outcomes first. <strong>Operational</strong> describes the current service result; <strong>At risk</strong> means the service still works while a required dependency is degraded. Critical core and security controls explain blast radius and likely causes.</p>
                    </div>
                    <div class="service-filter">
                        <label for="service-filter">Filter services</label>
                        <div class="service-filter-control">
                            <input id="service-filter" name="service-filter" type="search" autocomplete="off" placeholder="Name, role, status…" enterkeyhint="search">
                            <button type="button" id="service-filter-clear">Clear</button>
                            <button type="button" id="service-expand-issues">Issues</button>
                            <button type="button" id="service-collapse-all">Collapse</button>
                        </div>
                    </div>
                </div>
                <p class="health-board-meta" id="health-board-private-meta" hidden>Live view of <a href="/healthz">/healthz</a>.
                    <span id="health-board-freshness">Snapshot freshness unknown.</span>
                    <button type="button" class="health-refresh">Refresh</button>
                    <button type="button" class="health-cache-reset">Purge cache</button>
                </p>
                <div class="health-board-meta" id="owner-session-panel" hidden role="group" aria-label="Owner diagnostics access">
                    <span id="owner-session-state" role="status">Operator mode requires authentication.</span>
                    <button type="button" id="owner-session-login">Unlock diagnostics</button>
                    <a id="owner-session-keycloak" href="/api/ui/session/keycloak/login">Sign in with Keycloak</a>
                    <a id="owner-session-keycloak-switch" href="/api/ui/session/keycloak/login?switch=1">Use another account</a>
                    <button type="button" id="owner-session-logout" hidden>End owner session</button>
                    <form id="owner-session-form" hidden autocomplete="off">
                        <label for="owner-session-key">Diagnostics access key (not stored)</label>
                        <input id="owner-session-key" type="password" autocomplete="off" spellcheck="false">
                        <button type="submit">Unlock for 20 minutes</button>
                        <button type="button" id="owner-session-cancel">Cancel</button>
                    </form>
                </div>
                <div class="health-summary health-summary--neutral" id="health-summary">
                    <span class="health-led health-led--gray" id="health-summary-led" aria-hidden="true"></span>
                    <span id="health-summary-text">Loading read-only service directory…</span>
                </div>
                <div class="service-health-overview" id="service-health-overview" aria-live="polite">
                    <div class="service-overview-card service-overview-card--neutral"><span>Services</span><strong>Loading…</strong><small>User / experiment outcomes</small></div>
                    <div class="service-overview-card service-overview-card--neutral"><span>Critical core</span><strong>Loading…</strong><small>Shared failure foundations</small></div>
                    <div class="service-overview-card service-overview-card--neutral"><span>Security controls</span><strong>Loading…</strong><small>Control health & posture</small></div>
                    <div class="service-overview-card service-overview-card--neutral"><span>Shared platform</span><strong>Loading…</strong><small>Data & shared capabilities</small></div>
                    <div class="service-overview-card service-overview-card--neutral"><span>Observability</span><strong>Loading…</strong><small>Telemetry coverage</small></div>
                </div>

                <section id="public-services-panel" class="public-services-panel" aria-labelledby="public-services-title" hidden>
                    <div class="public-services-heading">
                        <div>
                            <h3 id="public-services-title">Service directory · public service status</h3>
                            <p class="health-board-meta">Temporary public read-only service directory, available from home or mobile without sign-in. When the authoritative catalog is unavailable, last-known names are shown with UNKNOWN status. Operator controls remain protected.</p>
                        </div>
                        <button type="button" id="public-services-refresh">Refresh statuses</button>
                    </div>
                    <p id="public-services-summary" class="health-board-meta" role="status">Loading service directory…</p>
                    <ul id="public-services-list" class="public-services-list" aria-label="Services and verified states"></ul>
                    <button type="button" id="public-services-show-all" hidden>Show all services</button>
                </section>

                <div id="owner-readonly-detail" hidden>
                <ul class="health-checks" id="health-checks"></ul>
                <p class="health-error" id="health-fetch-error" hidden></p>
                <div class="service-groups" id="health-services-groups" aria-live="polite"></div>

                <h3 class="health-subboard-title" id="sickz-board-title">Exposure security policy</h3>
                <p class="health-board-meta">Live view of <a href="/sickz">/sickz</a>.
                    <button type="button" class="health-refresh">Refresh</button>
                </p>
                <p class="health-board-meta"><code>/sickz</code> compares declared exposure intent with
                    external HTTP/TLS and read-only Cloudflare Tunnel evidence. Services with
                    <code>external=false</code> must stay unreachable from outside the home LAN. Services with
                    <code>external=true</code> must be reachable; when <code>tunnelSecure=true</code>, Cloudflare
                    protection is expected and verified. Direct <code>*.int.albandrieu.com</code> exposure is an
                    explicit weaker-security exception only with <code>tunnelSecure=false</code> and is shown as
                    an orange warning. Probes are skipped on the internal network unless a cloud/PaaS runtime is
                    detected. TLS trust is checked separately so certificate failures remain visible.</p>
                <div class="health-summary health-summary--neutral" id="sickz-summary">
                    <span class="health-led health-led--gray" id="sickz-summary-led" aria-hidden="true"></span>
                    <span id="sickz-summary-text">Loading sickz checks…</span>
                </div>
                <p class="health-board-meta" id="sickz-lan-hint" hidden style="margin-top: 0.35rem"></p>
                <div id="sickz-pfsense-wrap" class="sickz-pfsense-wrap" hidden></div>
                <ul class="health-checks" id="sickz-checks"></ul>
                <p class="health-error" id="sickz-fetch-error" hidden></p>
                </div>
            </section>


            <section class="truenas-platform" id="truenas-platform" hidden data-service-filter-target data-search-text="truenas core critical storage platform infrastructure https websocket api" aria-labelledby="truenas-platform-title">
                <div class="truenas-platform-heading">
                    <div>
                        <h3 class="health-subboard-title truenas-platform-title" id="truenas-platform-title">Core drill-down · TrueNAS platform + API</h3>
                        <p class="health-board-meta">Critical storage and VM host · separates TrueNAS HTTPS listener health from the authenticated TrueNAS WebSocket API.</p>
                    </div>
                    <span class="truenas-platform-state truenas-platform-state--neutral" id="truenas-platform-state">Loading…</span>
                </div>
                <div class="truenas-platform-target" id="truenas-platform-target">Private target · unlock owner diagnostics</div>
                <p class="truenas-flow-explanation">Diagnostic path, from the observer to TrueNAS. Each card shows the protocol, result and elapsed time. A gray dashed arrow means that evidence is unconfirmed. A red dashed arrow means that a step failed. No result is inferred from another step.</p>
                <div class="truenas-pipeline" id="truenas-pipeline" role="group" aria-label="TrueNAS diagnostic protocol path" aria-live="polite"></div>
                <div class="truenas-probe-summary" id="truenas-probe-summary">Loading homelab probe fan-out…</div>
                <details class="truenas-probe-details" id="truenas-probe-details">
                    <summary id="truenas-probe-details-summary">Homelab probe fan-out</summary>
                    <div class="truenas-probe-list" id="truenas-probe-list" aria-live="polite"></div>
                </details>
                <p class="health-error" id="truenas-platform-error" hidden></p>
            </section>


            <details class="runtime-topology" id="runtime-topology" hidden data-runtime-mode="{mode}" aria-labelledby="runtime-topology-title">
                <summary class="runtime-topology-heading">
                    <div>
                        <h3 id="runtime-topology-title">{runtime_title}</h3>
                        <p class="health-board-meta">{runtime_description}</p>
                    </div>
                    <span class="runtime-topology-state runtime-topology-state--warn" id="runtime-topology-state">Loading…</span>
                </summary>
                <div class="runtime-topology-grid">
                    <div class="runtime-topology-metric">
                        <span id="runtime-instance-label">{instance_label}</span>
                        <strong id="runtime-instance-count">—</strong>
                    </div>
                    <div class="runtime-topology-metric">
                        <span id="runtime-replica-label">{replica_label}</span>
                        <strong id="runtime-replica-count">{replica_value}</strong>
                    </div>
                    <div class="runtime-topology-metric">
                        <span>Aggregation</span>
                        <strong id="runtime-aggregation">—</strong>
                    </div>
                    <div class="runtime-topology-metric">
                        <span>Redis server memory</span>
                        <strong id="runtime-redis-memory">—</strong>
                    </div>
                    <div class="runtime-topology-metric">
                        <span>Redis DB keys</span>
                        <strong id="runtime-redis-keys">—</strong>
                    </div>
                    <div class="runtime-topology-metric">
                        <span>Redis clients</span>
                        <strong id="runtime-redis-clients">—</strong>
                    </div>
                    <div class="runtime-topology-metric">
                        <span>Redis ops / sec</span>
                        <strong id="runtime-redis-ops">—</strong>
                    </div>
                    <div class="runtime-topology-metric">
                        <span>Redis hit rate</span>
                        <strong id="runtime-redis-hit-rate">—</strong>
                    </div>
                    <div class="runtime-topology-metric">
                        <span>Redis evictions</span>
                        <strong id="runtime-redis-evictions">—</strong>
                    </div>
                </div>
                <p class="runtime-topology-note" id="runtime-redis-scope">Application Redis backend · provider attribution pending telemetry.</p>
                {cloud_budget_panel}
                <div class="runtime-topology-egress">
                    <span class="runtime-topology-label">Active egress IPs</span>
                    <div class="runtime-topology-pills" id="runtime-active-egress">Loading…</div>
                </div>
                <div class="runtime-topology-egress">
                    <span class="runtime-topology-label">Recent egress IPs · 24 h</span>
                    <div class="runtime-topology-pills" id="runtime-recent-egress">Loading…</div>
                </div>
                <div class="runtime-instance-list" id="runtime-instance-list" aria-live="polite"></div>
                <p class="runtime-topology-note" id="runtime-count-semantics">{runtime_note}</p>
            </details>

            <div class="cards">
                <div class="card">
                    <h3>Interactive API Docs</h3>
                    <p>Explore this API's endpoints with the interactive Swagger UI. Test requests and view response schemas in real-time.</p>
                    <a href="/docs">Open Swagger UI →</a>
                </div>
                <div class="card">
                    <h3>Sample Data</h3>
                    <p>Access sample JSON data through our REST API. Perfect for testing and development purposes.</p>
                    <a href="/api/data">Get Data →</a>
                </div>
            </div>
        </main>
        <script type="module" src="{asset_url("api-health-entry.js")}"></script>
    </body>
    </html>
    """
