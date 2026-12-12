"""Bounded JSON transport for private model-evaluation APIs."""

from __future__ import annotations

import json

import httpx

MAX_JSON_BYTES = 65536


def request_json(origin, path, *, headers, payload=None, timeout):
    """Call a pinned origin, never follow redirects or inherit proxy credentials.

    HTTP error bodies are discarded; successful JSON must be an object.
    Only callers choose the trusted origin. No automatic retries.
    """
    if not path.startswith("/") or path.startswith("//") or "\\" in path or any(ord(char) < 32 or ord(char) == 127 for char in path):
        raise ValueError("invalid API path")
    base = httpx.URL(origin)
    url = httpx.URL(origin + path)
    if (
        base.scheme not in {"http", "https"}
        or not base.host
        or base.userinfo
        or base.query
        or base.fragment
        or base.path != "/"
        or url.userinfo
        or url.fragment
        or (url.scheme, url.host, url.port) != (base.scheme, base.host, base.port)
    ):
        raise ValueError("invalid API origin")
    request_headers = {**headers, "Accept-Encoding": "identity", "Accept": "application/json"}
    method = "GET" if payload is None else "POST"
    kwargs = {} if payload is None else {"json": payload}
    try:
        with (
            httpx.Client(trust_env=False, follow_redirects=False, timeout=timeout) as client,
            client.stream(method, url, headers=request_headers, **kwargs) as response,
        ):
            status = response.status_code
            if not 200 <= status < 300:
                return status, {}
            if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("unexpected response encoding")
            data = bytearray()
            for chunk in response.iter_raw(chunk_size=8192):
                if len(data) + len(chunk) > MAX_JSON_BYTES:
                    raise ValueError("response too large")
                data.extend(chunk)
            result = json.loads(data) if data else {}
            if not isinstance(result, dict):
                raise ValueError("unexpected JSON response")
            return status, result
    except httpx.HTTPError:
        # Keep the existing CLI error contract without exposing URL or headers.
        raise OSError("private API transport unavailable") from None
