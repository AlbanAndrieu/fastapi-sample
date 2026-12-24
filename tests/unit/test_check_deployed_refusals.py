"""Recette rejouable des refus RoutePolicy sur une image déployée (harden-routepolicy-ci-p2 1.1)."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import json
from pathlib import Path
import threading

import pytest

from nabla.route_policy import Credential, route_policy_for

SPEC = importlib.util.spec_from_file_location("check_deployed_refusals", Path(__file__).resolve().parents[2] / "scripts/check-deployed-refusals.py")
assert SPEC and SPEC.loader
TOOL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TOOL)

DETAIL = b'{"detail":"Missing or invalid operational access key"}'


@pytest.fixture
def runtime():
    """Serveur local : refuse tout par défaut ; `answers` remplace la réponse d'un chemin."""
    answers: dict[str, tuple[int, bytes]] = {"/v2/version": (200, b'{"release_version":"1.0.0","deployment_id":"d"}')}
    seen: list[dict[str, str]] = []

    class Handler(BaseHTTPRequestHandler):
        def _reply(self) -> None:
            seen.append(dict(self.headers.items()))
            status, body = answers.get(self.path, (401, DETAIL))
            self.send_response(status)
            if status == 302:
                self.send_header("Location", "/v2/version")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = _reply

        def log_message(self, *_args: object) -> None:
            """Silence."""

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", answers, seen
    server.shutdown()
    server.server_close()


def test_every_probed_route_is_declared_private() -> None:
    for method, path in [*TOOL.ANONYMOUS, *(("GET", path) for path in TOOL.CREDENTIAL_PATHS)]:
        assert route_policy_for(path, method=method).credential is not Credential.NONE, path


def test_refusing_runtime_passes_without_leaking_probe_values(runtime, capsys) -> None:
    base_url, _answers, seen = runtime
    assert TOOL.main(["--base-url", base_url]) == 0
    output = capsys.readouterr().out
    report = json.loads(output)
    assert report["verdict"] == "PASS"
    assert report["deployed"]["release_version"] == "1.0.0"
    assert "Bearer" not in output
    assert "clé" not in output
    assert all(headers["User-Agent"] == TOOL.USER_AGENT for headers in seen)


@pytest.mark.parametrize(
    ("answer", "code"),
    [
        ((200, b"{}"), 1),
        ((302, b""), 1),
        ((404, DETAIL), 1),
        ((422, DETAIL), 1),
        ((500, b"Internal Server Error"), 1),
        ((403, b"error code: 1010"), 2),
        ((503, DETAIL), 0),
    ],
)
def test_only_an_application_refusal_counts(runtime, answer, code) -> None:
    base_url, answers, _seen = runtime
    answers["/api/homelab/status"] = answer
    assert TOOL.main(["--base-url", base_url]) == code


def test_unknown_version_or_unreachable_host_is_not_a_pass(runtime) -> None:
    base_url, answers, _seen = runtime
    answers["/v2/version"] = (200, b"<html>")
    assert TOOL.main(["--base-url", base_url]) == 2
    assert TOOL.main(["--base-url", "http://127.0.0.1:9"]) == 2


@pytest.mark.parametrize("url", ["file:///etc/passwd", "https://user@host.test", "https://host.test/api", "host.test"])
def test_base_url_must_be_a_plain_origin(url) -> None:
    with pytest.raises(SystemExit):
        TOOL.main(["--base-url", url])
