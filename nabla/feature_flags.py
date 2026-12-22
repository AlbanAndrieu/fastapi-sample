"""Lazy feature-flag client construction.

Importing configuration must not contact external feature-flag services. Clients are
created and initialized only when their explicit getters are called.
"""

import os
import warnings
from functools import lru_cache
from typing import Any

import requests
import urllib3
from statsig_python_core import Statsig, StatsigOptions
from UnleashClient import RequestsTransport, UnleashClient
from UnleashClient.config import IdentityOptions, MetricsOptions, PollingOptions

from nabla.settings.feature_flags import StatsigSettings, UnleashSettings

_IMPORT_UNLEASH_SETTINGS = UnleashSettings.from_mapping(os.environ)
UNLEASH_API_URL = _IMPORT_UNLEASH_SETTINGS.api_url
UNLEASH_APP_NAME = _IMPORT_UNLEASH_SETTINGS.unleash_app_name
UNLEASH_INSTANCE_ID = _IMPORT_UNLEASH_SETTINGS.instance_id
_IMPORT_STATSIG_SETTINGS = StatsigSettings.from_mapping(os.environ)
STATSIG_API_KEY = _IMPORT_STATSIG_SETTINGS.api_key or "XXX"


def get_unleash_settings() -> UnleashSettings:
    """Return Unleash settings from the current process environment."""
    return UnleashSettings.from_mapping(os.environ)


def get_statsig_settings() -> StatsigSettings:
    """Return Statsig settings from the current process environment."""
    return StatsigSettings.from_mapping(os.environ)


def unleash_ssl_verify_enabled() -> bool:
    """Return whether Unleash HTTP clients should verify TLS certificates."""
    return get_unleash_settings().unleash_ssl_verify


def unleash_requests_kwargs(
    settings: UnleashSettings | None = None,
) -> dict[str, bool | str]:
    """Build requests options used by UnleashClient."""
    current = settings or get_unleash_settings()
    if current.unleash_ca_bundle:
        return {"verify": current.unleash_ca_bundle}
    if current.unleash_ssl_verify:
        return {"verify": True}
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    warnings.filterwarnings(
        "ignore",
        category=urllib3.exceptions.InsecureRequestWarning,
    )
    return {"verify": False}


def unleash_timeout_seconds() -> int:
    """Return the configured Unleash request timeout."""
    return get_unleash_settings().unleash_request_timeout


def unleash_is_configured() -> bool:
    """Return whether current Unleash credentials are usable."""
    return get_unleash_settings().configured


class _VerifiedSession(requests.Session):
    """Apply the configured TLS policy even when REQUESTS_CA_BUNDLE is set.

    ``Session.verify`` alone loses to the environment; a per-request value wins.
    """

    def __init__(self, verify: bool | str) -> None:
        super().__init__()
        self._configured_verify = verify

    def merge_environment_settings(self, url: Any, proxies: Any, stream: Any, verify: Any, cert: Any) -> Any:
        return super().merge_environment_settings(url, proxies, stream, self._configured_verify if verify is None else verify, cert)


@lru_cache(maxsize=1)
def get_unleash_client() -> UnleashClient:
    """Create and initialize the Unleash client on first use only."""
    settings = get_unleash_settings()
    if not settings.configured:
        raise RuntimeError(
            "UNLEASH_INSTANCE_ID must be configured when UNLEASH_ENABLED=true",
        )

    client = UnleashClient(
        url=settings.api_url,
        app_name=settings.unleash_app_name,
        identity=IdentityOptions(instance_id=settings.instance_id),
        mode=PollingOptions(interval=settings.unleash_refresh_interval),
        metrics=MetricsOptions(
            interval=settings.unleash_metrics_interval,
            disabled=settings.unleash_disable_metrics,
        ),
        # SDK 7 owns the retry count (3); UNLEASH_REQUEST_RETRIES has no equivalent.
        transport=RequestsTransport(
            _VerifiedSession(unleash_requests_kwargs(settings)["verify"]),
            timeout=settings.unleash_request_timeout,
        ),
    )
    client.initialize_client()
    return client


class LazyUnleashClient:
    """Compatibility proxy that defers Unleash construction until first use."""

    def __getattr__(self, name: str) -> Any:
        return getattr(get_unleash_client(), name)

    def is_enabled(self, feature_name: str, *args: Any, **kwargs: Any) -> bool:
        """Treat every flag as off while Unleash is not configured (local dev)."""
        if not unleash_is_configured():
            return False
        return get_unleash_client().is_enabled(feature_name, *args, **kwargs)


unleash_client = LazyUnleashClient()


@lru_cache(maxsize=1)
def get_statsig_client() -> Statsig:
    """Create and initialize Statsig on first explicit use only."""
    settings = get_statsig_settings()
    if not settings.configured:
        raise RuntimeError(
            "STATSIG_API_KEY must be configured before Statsig startup",
        )

    options = StatsigOptions()
    options.environment = settings.statsig_environment
    statsig = Statsig(settings.api_key, options)
    statsig.initialize().wait()
    return statsig
