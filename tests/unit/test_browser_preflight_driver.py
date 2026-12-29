"""Le préflight reste explicite quand le driver local ne peut pas démarrer."""

import asyncio
import importlib.util
from pathlib import Path

import pytest


SPEC = importlib.util.spec_from_file_location(
    "browser_preflight_driver",
    Path(__file__).resolve().parents[2] / "scripts/diagnose-api-ui-freeze.py",
)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


@pytest.mark.parametrize("message", ["Connection closed while reading from the driver", "unexpected programming error"])
def test_preflight_classifies_only_known_driver_disconnect(monkeypatch, message):
    class Driver:
        async def __aenter__(self):
            raise Exception(message)

        async def __aexit__(self, *_args):
            return False

    monkeypatch.setattr(MODULE, "async_playwright", Driver)
    if message == "unexpected programming error":
        with pytest.raises(Exception, match=message):
            asyncio.run(MODULE.check_browser_preflight())
    else:
        report = asyncio.run(MODULE.check_browser_preflight())
        assert report["state"] == "playwright_driver_unavailable"
        assert report["network_requests_sent"] == 0
