"""Read-only TrueNAS 26 adapter using the official WebSocket API client."""

from __future__ import annotations

import importlib
import logging
import os
import socket
import ssl
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlsplit, urlunsplit

from nabla.settings.homelab import (
    DEFAULT_TRUENAS_URL,
    DEFAULT_TRUENAS_WS_PATH,
    TrueNASProviderSettings,
)

_DEFAULT_API_PATH = DEFAULT_TRUENAS_WS_PATH
_DEFAULT_CALL_TIMEOUT_SEC = 3.0
_HEALTH_CALL_TIMEOUT_SEC = 2.0
logger = logging.getLogger(__name__)
_TALOS_VM_NAMES = ("taloscp01", "taloswk01", "taloswk02")
# Single control-plane mode (nabla-compose#469): workers may be stopped on purpose and rejoin on vm.start.
_TALOS_REQUIRED_VMS = ("taloscp01",)


def _talos_vm_snapshot(vms: list[dict[str, Any]]) -> dict[str, Any]:
    """Summarize only the expected Talos VM runtime without exposing VM config."""
    by_name = {str(vm.get("name") or ""): vm for vm in vms if isinstance(vm, dict) and str(vm.get("name") or "") in _TALOS_VM_NAMES}
    rows: list[dict[str, str]] = []
    running: set[str] = set()
    for name in _TALOS_VM_NAMES:
        vm = by_name.get(name)
        status = vm.get("status") if isinstance(vm, dict) else None
        state = str(status.get("state") or "MISSING") if isinstance(status, dict) else "MISSING"
        if state.upper() == "RUNNING":
            running.add(name)
        rows.append({"name": name, "state": state})
    healthy = all(name in running for name in _TALOS_REQUIRED_VMS)
    return {
        "reachable": healthy,
        "state": "ok" if healthy else "fail",
        "probe": "truenas_vm_query",
        "evidence": "vm_runtime",
        "expected_vms": len(_TALOS_VM_NAMES),
        "running_vms": len(running),
        "required_vms": list(_TALOS_REQUIRED_VMS),
        # Stopped workers are spare capacity, not an outage.
        "standby_vms": [name for name in _TALOS_VM_NAMES if name not in running and name not in _TALOS_REQUIRED_VMS],
        "vms": rows,
    }


class TrueNASClientProtocol(Protocol):
    """Subset of the official TrueNAS client used by this adapter."""

    def __enter__(self) -> TrueNASClientProtocol: ...

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None: ...

    def login_with_api_key(self, username: str, api_key: str) -> Any: ...

    def call(self, method: str, *params: Any) -> Any: ...


@dataclass(frozen=True, slots=True)
class TrueNASSettings:
    """Configuration for read-only TrueNAS 26 JSON-RPC access."""

    url: str = DEFAULT_TRUENAS_URL
    username: str = ""
    api_key: str = ""
    verify_ssl: bool = True
    websocket_path: str = _DEFAULT_API_PATH
    call_timeout: float = _DEFAULT_CALL_TIMEOUT_SEC

    @classmethod
    def from_environment(cls) -> TrueNASSettings | None:
        """Load the canonical FastAPI TrueNAS observer credential pair."""
        environment = TrueNASProviderSettings()
        username = environment.adapter_username
        api_key = environment.adapter_api_key
        if not username or not api_key:
            return None

        return cls(
            url=environment.url,
            username=username,
            api_key=api_key,
            verify_ssl=environment.verify_ssl,
            websocket_path=environment.websocket_path,
        )

    @property
    def websocket_uri(self) -> str:
        """Normalize an HTTP(S) URL to the configured JSON-RPC WebSocket endpoint."""
        parsed = urlsplit(self.url)
        scheme = {
            "https": "wss",
            "http": "ws",
            "wss": "wss",
            "ws": "ws",
        }.get(parsed.scheme.lower())
        if scheme is None or not parsed.netloc:
            raise ValueError("TRUENAS_URL must be an HTTP(S) or WS(S) URL with a host")

        path = parsed.path.rstrip("/")
        configured_path = "/" + self.websocket_path.lstrip("/")
        if not path or path == "/":
            path = configured_path
        elif not path.endswith(configured_path):
            path = f"{path}{configured_path}"
        return urlunsplit((scheme, parsed.netloc, path, "", ""))

    @property
    def hostname(self) -> str | None:
        """Return the configured TrueNAS host without exposing credentials."""
        return urlsplit(self.url).hostname


def truenas_url() -> str:
    """Return the single configured TrueNAS endpoint used by every probe."""
    effective_url = TrueNASProviderSettings().url
    logger.debug("TrueNAS runtime endpoint: TRUENAS_URL=%s", effective_url)
    return effective_url


def truenas_host_port() -> tuple[str, int]:
    """Return the host and effective port derived from :envvar:`TRUENAS_URL`."""
    parsed = urlsplit(truenas_url())
    if parsed.scheme.lower() not in {"http", "https", "ws", "wss"} or not parsed.hostname:
        raise ValueError("TRUENAS_URL must be an HTTP(S) or WS(S) URL with a host")
    default_port = 443 if parsed.scheme.lower() in {"https", "wss"} else 80
    return parsed.hostname, parsed.port or default_port


def _no_proxy_matches(hostname: str) -> bool:
    """Mirror websocket-client domain NO_PROXY matching without exposing its value."""
    raw = os.getenv("no_proxy", os.getenv("NO_PROXY", "")).replace(" ", "")
    for entry in (item for item in raw.split(",") if item):
        if entry == "*" or hostname == entry:
            return True
        domain = entry.lstrip(".")
        if domain and (hostname == domain or hostname.endswith(f".{domain}")):
            return True
    return False


def _websocket_proxy_route(hostname: str | None) -> str:
    """Describe whether websocket-client can select an HTTPS proxy, without secrets."""
    if not hostname:
        return "unknown"
    if _no_proxy_matches(hostname):
        return "bypass"
    proxy_configured = bool(
        os.getenv("https_proxy", "").strip() or os.getenv("HTTPS_PROXY", "").strip(),
    )
    return "proxy_candidate" if proxy_configured else "direct"


def _exception_chain(exc: BaseException) -> list[BaseException]:
    """Return a bounded cause/context chain for network error classification."""
    chain: list[BaseException] = []
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        chain.append(current)
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return chain


def _truenas_failure_stage(exc: BaseException) -> str:
    """Classify TrueNAS WebSocket/API failures for runtime diagnostics."""
    chain = _exception_chain(exc)
    message = " ".join(str(item) for item in chain).casefold()
    class_names = {item.__class__.__name__.casefold() for item in chain}

    if any(isinstance(item, socket.gaierror) for item in chain) or any(
        marker in message
        for marker in (
            "name or service not known",
            "temporary failure in name resolution",
            "getaddrinfo failed",
        )
    ):
        return "dns"
    if any(isinstance(item, ssl.SSLError) for item in chain) or any(
        marker in message
        for marker in (
            "certificate verify failed",
            "hostname mismatch",
            "ssl:",
            "tls",
        )
    ):
        return "tls"
    if any(isinstance(item, ConnectionResetError) for item in chain):
        return "connection_reset"
    if "connection refused" in message or "connectionrefusederror" in class_names:
        return "connect_refused"
    if "network is unreachable" in message or "no route to host" in message:
        return "network_unreachable"
    if "timeout" in message or any("timeout" in name for name in class_names):
        return "connect_timeout"
    if any(
        marker in message
        for marker in (
            "you are not allowed to access this resource",
            "policy violation",
        )
    ):
        return "source_allowlist"
    if any(marker in message for marker in ("unauthorized", "authentication", "invalid credentials", "api key")):
        return "authentication"
    if "websocket" in message or any("websocket" in name for name in class_names):
        return "websocket"
    return "api"


def _rpc_failure_stage(exc: BaseException) -> str:
    """Classify a JSON-RPC failure after authenticated WebSocket setup."""
    stage = _truenas_failure_stage(exc)
    if stage == "source_allowlist":
        return "access_denied"
    if stage == "connect_timeout":
        return "api_call_timeout"
    return stage


def _load_client_factory() -> Any:
    """Load the official client lazily, without adding startup work."""
    try:
        module = importlib.import_module("truenas_api_client")
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "TrueNAS credentials are configured but truenas_api_client is not installed",
        ) from exc
    return module.Client


class TrueNASHealthProbeError(RuntimeError):
    """Preserve the failing TrueNAS health phase without exposing credentials."""

    def __init__(
        self,
        *,
        phase: str,
        stage: str,
        cause: BaseException,
        method: str,
        authenticated: bool,
    ) -> None:
        super().__init__(str(cause).strip() or cause.__class__.__name__)
        self.phase = phase
        self.stage = stage
        self.method = method
        self.authenticated = authenticated
        self.exception_type = cause.__class__.__name__


class TrueNASReadOnlyAdapter:
    """Small synchronous adapter over the TrueNAS 26 official WebSocket client."""

    def __init__(
        self,
        settings: TrueNASSettings,
        *,
        client_factory: Any | None = None,
    ) -> None:
        self.settings = settings
        self._client_factory = client_factory or _load_client_factory()

    def _connect(
        self,
        *,
        call_timeout: float | None = None,
    ) -> TrueNASClientProtocol:
        client: TrueNASClientProtocol = self._client_factory(
            uri=self.settings.websocket_uri,
            call_timeout=self.settings.call_timeout if call_timeout is None else call_timeout,
            verify_ssl=self.settings.verify_ssl,
        )
        return client

    def _call(self, method: str, *params: Any) -> Any:
        """Authenticate once for a single read-only JSON-RPC call."""
        started = time.perf_counter()
        uri = self.settings.websocket_uri
        proxy_route = _websocket_proxy_route(self.settings.hostname)
        phase = "connect"
        try:
            with self._connect() as client:
                phase = "authentication"
                client.login_with_api_key(self.settings.username, self.settings.api_key)
                phase = "call"
                result = client.call(method, *params)
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000)
            logger.warning(
                "TrueNAS API probe failed method=%s uri=%s verify_ssl=%s proxy_route=%s phase=%s stage=%s exception=%s elapsed_ms=%s error=%s",
                method,
                uri,
                self.settings.verify_ssl,
                proxy_route,
                phase,
                _truenas_failure_stage(exc),
                exc.__class__.__name__,
                elapsed_ms,
                str(exc)[:500],
            )
            raise
        logger.debug(
            "TrueNAS API probe succeeded method=%s uri=%s verify_ssl=%s proxy_route=%s elapsed_ms=%s",
            method,
            uri,
            self.settings.verify_ssl,
            proxy_route,
            round((time.perf_counter() - started) * 1000),
        )
        return result

    @contextmanager
    def read_only_session(
        self,
        *,
        call_timeout: float | None = None,
    ) -> Iterator[TrueNASClientProtocol]:
        """Authenticate once and yield the client for several read-only calls.

        Connection and authentication failures are classified as
        TrueNASHealthProbeError; failures raised by the caller's own calls
        propagate unchanged so each call can be optional.
        """
        phase = "connect"
        try:
            with self._connect(call_timeout=call_timeout) as client:
                phase = "authentication"
                client.login_with_api_key(self.settings.username, self.settings.api_key)
                phase = "call"
                yield client
        except Exception as exc:
            if phase == "call":
                raise
            logger.warning(
                "TrueNAS API session failed uri=%s phase=%s stage=%s exception=%s",
                self.settings.websocket_uri,
                phase,
                _truenas_failure_stage(exc),
                exc.__class__.__name__,
            )
            raise TrueNASHealthProbeError(
                phase=phase,
                stage=_truenas_failure_stage(exc),
                cause=exc,
                method="auth.login_with_api_key" if phase == "authentication" else "connect",
                authenticated=False,
            ) from exc

    def system_version(self) -> str:
        """Return the TrueNAS software version."""
        result = self._call("system.version")
        if not isinstance(result, str):
            raise RuntimeError("TrueNAS system.version returned an unexpected payload")
        return result

    def list_apps(self) -> list[dict[str, Any]]:
        """Return installed app inventory through the v26 ``app.query`` method."""
        result = self._call("app.query")
        if not isinstance(result, list):
            raise RuntimeError("TrueNAS app.query returned an unexpected payload")
        return [item for item in result if isinstance(item, dict)]

    def health_snapshot(self) -> dict[str, Any]:
        """Return a compact non-secret version/app view suitable for health APIs."""
        started = time.perf_counter()
        uri = self.settings.websocket_uri
        proxy_route = _websocket_proxy_route(self.settings.hostname)
        phase = "connect"
        method = "connect"
        authenticated = False
        timings: dict[str, int | None] = {}
        connect_started = time.perf_counter()
        try:
            with self._connect(call_timeout=_HEALTH_CALL_TIMEOUT_SEC) as client:
                timings["websocket"] = _elapsed_ms(connect_started)
                phase = "authentication"
                method = "auth.login_with_api_key"
                auth_started = time.perf_counter()
                client.login_with_api_key(self.settings.username, self.settings.api_key)
                timings["authentication"] = _elapsed_ms(auth_started)
                authenticated = True

                # system.version is the lightweight authenticated liveness proof.
                # Inventory RPCs are enrichment and must not invalidate proven API
                # availability when they are slow or temporarily unavailable.
                phase = "call"
                method = "system.version"
                system_started = time.perf_counter()
                version = client.call(method)
                timings["system_version"] = _elapsed_ms(system_started)

                method = "app.query"
                apps, app_inventory = _query_optional_apps(client, uri)

                method = "vm.query"
                vms, vm_error_type, timings["vm_query"] = _query_optional_vms(client, uri)
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000)
            failure_stage = _health_failure_stage(phase, exc)
            logger.warning(
                "TrueNAS API health probe failed method=%s uri=%s verify_ssl=%s proxy_route=%s phase=%s stage=%s exception=%s elapsed_ms=%s error=%s",
                method,
                uri,
                self.settings.verify_ssl,
                proxy_route,
                phase,
                failure_stage,
                exc.__class__.__name__,
                elapsed_ms,
                str(exc)[:500],
            )
            raise TrueNASHealthProbeError(
                phase=phase,
                stage=failure_stage,
                cause=exc,
                method=method,
                authenticated=authenticated,
            ) from exc
        logger.info(
            "TrueNAS API health probe succeeded uri=%s verify_ssl=%s proxy_route=%s elapsed_ms=%s",
            uri,
            self.settings.verify_ssl,
            proxy_route,
            round((time.perf_counter() - started) * 1000),
        )
        if not isinstance(version, str) or not isinstance(apps, list):
            raise RuntimeError("TrueNAS API returned an unexpected health payload")

        result: dict[str, Any] = {
            "reachable": True,
            "authenticated": True,
            "version": version,
            "websocket_elapsed_ms": timings.get("websocket"),
            "authentication_elapsed_ms": timings.get("authentication"),
            "api_elapsed_ms": timings.get("system_version"),
            "system_version_elapsed_ms": timings.get("system_version"),
            "health_call_timeout_seconds": _HEALTH_CALL_TIMEOUT_SEC,
            "app_inventory": app_inventory,
            "talos": {
                **_talos_snapshot_or_unknown(vms, vm_error_type),
                "elapsed_ms": timings.get("vm_query"),
            },
        }
        if app_inventory["state"] == "ok":
            result["apps"] = _sanitized_app_rows(apps)
        return result


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _health_failure_stage(phase: str, exc: BaseException) -> str:
    """Refine transport failure stages once the probe reached the RPC phase."""
    failure_stage = _truenas_failure_stage(exc)
    if phase == "call" and failure_stage == "source_allowlist":
        return "access_denied"
    if phase == "call" and failure_stage == "connect_timeout":
        return "api_call_timeout"
    return failure_stage


def _query_optional_apps(client: Any, uri: str) -> tuple[Any, dict[str, Any]]:
    """Return ``app.query`` rows and inventory metadata; failures only warn."""
    app_inventory: dict[str, Any] = {
        "state": "ok",
        "available": True,
        "error_type": None,
        "failure_stage": None,
        "elapsed_ms": None,
    }
    app_started = time.perf_counter()
    try:
        apps = client.call("app.query")
        app_inventory["elapsed_ms"] = _elapsed_ms(app_started)
    except Exception as app_exc:
        app_inventory["elapsed_ms"] = _elapsed_ms(app_started)
        apps = []
        app_inventory["state"] = "warn"
        app_inventory["available"] = False
        app_inventory["error_type"] = app_exc.__class__.__name__
        app_inventory["failure_stage"] = _rpc_failure_stage(app_exc)
        logger.warning(
            "TrueNAS optional app inventory unavailable uri=%s stage=%s exception=%s",
            uri,
            app_inventory["failure_stage"],
            app_inventory["error_type"],
        )
    return apps, app_inventory


def _query_optional_vms(client: Any, uri: str) -> tuple[Any, str | None, int]:
    """Return ``vm.query`` rows, an optional error type and elapsed time."""
    vm_started = time.perf_counter()
    try:
        vms = client.call("vm.query", [], {"select": ["name", "status.state"]})
    except Exception as vm_exc:
        elapsed_ms = _elapsed_ms(vm_started)
        # VM_READ is deliberately optional during the RBAC rollout.
        # A missing VM capability must not invalidate proven TrueNAS
        # liveness or the application inventory.
        vm_error_type = vm_exc.__class__.__name__
        logger.warning(
            "TrueNAS optional Talos VM observation unavailable uri=%s exception=%s",
            uri,
            vm_error_type,
        )
        return None, vm_error_type, elapsed_ms
    return vms, None, _elapsed_ms(vm_started)


def _talos_snapshot_or_unknown(vms: Any, vm_error_type: str | None) -> dict[str, Any]:
    if isinstance(vms, list):
        return _talos_vm_snapshot([item for item in vms if isinstance(item, dict)])
    return {
        "reachable": None,
        "state": "unknown",
        "skipped": True,
        "reason": "TrueNAS vm.query unavailable; VM_READ is required",
        "probe": "truenas_vm_query",
        "evidence": "vm_runtime",
        "error_type": vm_error_type,
    }


def _sanitized_container_details(app: dict[str, Any]) -> list[dict[str, str]]:
    workloads = app.get("active_workloads")
    containers = workloads.get("container_details") if isinstance(workloads, dict) else None
    if not isinstance(containers, list):
        return []
    return [{key: str(container[key]) for key in ("service_name", "image", "state") if container.get(key) is not None} for container in containers if isinstance(container, dict)]


def _sanitized_app_rows(apps: list[Any]) -> list[dict[str, Any]]:
    """Return non-secret app inventory rows from raw ``app.query`` payloads."""
    app_rows: list[dict[str, Any]] = []
    for app in apps:
        if not isinstance(app, dict):
            continue
        app_id = str(app.get("id") or app.get("name") or "unknown")
        row: dict[str, Any] = {
            "id": app_id,
            "name": str(app.get("name") or app_id),
            "state": str(app.get("state") or "UNKNOWN"),
            "upgrade_available": bool(app.get("upgrade_available", False)),
        }
        sanitized = _sanitized_container_details(app)
        if sanitized:
            row["active_workloads"] = {"container_details": sanitized}
        app_rows.append(row)
    return app_rows


def build_truenas_adapter() -> TrueNASReadOnlyAdapter | None:
    """Build the optional adapter from runtime configuration."""
    settings = TrueNASSettings.from_environment()
    if settings is None:
        return None
    return TrueNASReadOnlyAdapter(settings)


def observe_truenas_api() -> dict[str, Any] | None:
    """Read TrueNAS only when an explicit username + API key are configured."""
    adapter = build_truenas_adapter()
    return adapter.health_snapshot() if adapter is not None else None
