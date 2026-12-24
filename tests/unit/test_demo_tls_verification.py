"""Regression: demo requests must not disable verification."""

import ast
from pathlib import Path

from fastapi_featureflags import FeatureFlags

from nabla.api.demo import demo


def test_demo_requests_verify_certificates():
    source = Path(__file__).resolve().parents[2] / "nabla/api/demo/integration.py"
    tree = ast.parse(source.read_text())
    requests = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "requests"
        and node.func.attr == "request"
    ]
    assert len(requests) == 3
    for call in requests:
        for keyword in call.keywords:
            if keyword.arg == "verify":
                assert isinstance(keyword.value, ast.Constant)
                assert keyword.value.value is True


def test_demo_dispatch_keeps_tls_and_encodes_customer():
    """Régression CodeQL 216/220 : pas de verify=False ni d'URL interpolée."""
    source = Path(__file__).resolve().parents[2] / "nabla/api/demo/demo.py"
    tree = ast.parse(source.read_text())
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "requests"
    ]
    assert calls, "dispatch_customer doit appeler requests"
    for call in calls:
        keywords = {k.arg: k.value for k in call.keywords}
        verify = keywords.get("verify")
        assert verify is None or (isinstance(verify, ast.Constant) and verify.value is True)
        # Une URL construite dynamiquement ne porte jamais la requête utilisateur.
        dynamic = [a for a in call.args if isinstance(a, ast.JoinedStr)]
        for url in dynamic:
            assert "?" not in ast.unparse(url), "requête utilisateur interpolée dans l'URL"
            assert "params" in keywords, "le client doit passer par params, pas par l'URL"


def test_internal_api_really_dispatches_each_customer(monkeypatch):
    """Régression : dispatch_customer async appelé sans await n'envoyait rien."""
    calls = []

    class _Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"ETA": 42}

    def _fake_get(url, params, timeout):
        calls.append(params["customer"])
        return _Response()

    monkeypatch.setattr(FeatureFlags, "handle_feature", lambda _name: None)
    monkeypatch.setattr(FeatureFlags, "is_enabled", lambda _name: True)
    monkeypatch.setattr(demo.requests, "get", _fake_get)

    assert demo.demo_internal_api() == 200
    assert calls == [123, 392, 731, 567]
