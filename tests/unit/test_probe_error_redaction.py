"""Les erreurs de sonde exposées par les API santé ne divulguent aucun identifiant."""

import httpx

from nabla.api.health_probe_utils import normalize_probe_error, normalize_probe_result_errors

# Valeur synthétique assemblée : aucun littéral ressemblant à un secret dans le dépôt.
PASSWORD = "-".join(("synthetic", "probe", "value"))
URL = "https://observer:" + PASSWORD + "@upstream.example/api"


def test_url_credentials_and_query_keys_are_redacted():
    url = "https://observer:" + PASSWORD + "@nas.example/api?" + "api_key=" + PASSWORD + "&page=1"
    message = f"ConnectError for url '{url}'"
    error = normalize_probe_error(message)
    assert PASSWORD not in error
    assert "https://observer:[REDACTED]@nas.example" in error
    assert "page=1" in error


def test_redaction_happens_before_truncation():
    message = "x" * 486 + f" token={PASSWORD}"
    assert PASSWORD[:4] not in normalize_probe_error(message)


def test_result_error_field_is_redacted_and_plain_errors_kept():
    result = normalize_probe_result_errors({"reachable": False, "error": f"password={PASSWORD}"})
    assert result == {"reachable": False, "error": "password=[REDACTED]"}
    assert normalize_probe_error("timed out") == "timed out"
    assert normalize_probe_error("Cloudflare Tunnel Error 1033") == "Cloudflare Tunnel error"


def test_appwrite_upstream_error_is_redacted(test_app, monkeypatch) -> None:
    """La 502 Appwrite n'expose pas le mot de passe d'une URL amont."""

    def _boom() -> dict:
        raise ValueError("upstream failed " + URL)

    monkeypatch.setattr("nabla.api.appwrite_route.appwrite_health", _boom)
    response = test_app.get("/v1/appwrite/health")
    assert response.status_code == 502
    assert PASSWORD not in response.text


def test_searxng_transport_and_body_errors_are_redacted(test_app, monkeypatch, unit_ops_access) -> None:
    """Ni l'erreur de transport ni le corps amont SearXNG ne renvoient un secret."""
    real_client = httpx.Client
    monkeypatch.setenv("SEARXNG_URL", "http://searxng.test:8080/")
    for handler in (
        lambda request: (_ for _ in ()).throw(httpx.ConnectError("connect failed " + URL)),
        lambda request: httpx.Response(500, text="proxy error " + URL),
    ):
        monkeypatch.setattr(
            "nabla.integrations.searxng_search.httpx.Client",
            lambda handler=handler, **kw: real_client(transport=httpx.MockTransport(handler), **kw),
        )
        response = test_app.post("/v1/searxng/search", json={"query": "hello"}, headers=unit_ops_access)
        assert response.status_code == 502
        assert PASSWORD not in response.text
