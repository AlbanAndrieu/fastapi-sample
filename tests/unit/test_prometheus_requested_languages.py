from types import SimpleNamespace

from nabla.utils.prometheus import http_requested_languages_total


def _make_info(headers: dict[str, str]):
    return SimpleNamespace(request=SimpleNamespace(headers=headers))


def test_requested_languages_missing_header_is_ignored() -> None:
    instrumentation = http_requested_languages_total()
    instrumentation(_make_info({}))


def test_requested_languages_parses_values_without_crashing() -> None:
    instrumentation = http_requested_languages_total()
    instrumentation(_make_info({"Accept-Language": "fr-FR, en-US;q=0.9, fr-FR;q=0.8"}))
