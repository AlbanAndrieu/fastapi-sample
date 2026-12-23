"""Les erreurs de sonde exposées par les API santé ne divulguent aucun identifiant."""

from nabla.api.health_probe_utils import normalize_probe_error, normalize_probe_result_errors

# Valeur synthétique assemblée : aucun littéral ressemblant à un secret dans le dépôt.
PASSWORD = "-".join(("synthetic", "probe", "value"))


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
