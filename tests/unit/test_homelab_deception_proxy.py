"""Synthetic fixtures only. No API, LAN or runtime access."""

import pytest

from nabla.api.homelab_deception_proxy import project_proxy_summary


def fixture():
    return {
        "schemaVersion": 1,
        "sensor": "mitmproxy",
        "scope": "synthetic-lab",
        "localResponses": 1,
        "markerBlocked": 2,
        "policyBlocked": 0,
        "upstreamDenied": 0,
        "limitReached": False,
    }


def test_proxy_summary_never_certifies_isolation():
    result = project_proxy_summary(fixture())
    assert result["markerBlocked"] == 2
    assert result["status"] == "OBSERVED_NOT_CERTIFIED"
    assert result["provenanceVerified"] is False
    assert result["isolationVerified"] is False
    assert result["publicationAuthorized"] is False


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("rawBody", "PRIVATE"),
        ("schemaVersion", True),
        ("scope", "production"),
        ("markerBlocked", True),
        ("markerBlocked", -1),
        ("markerBlocked", 100_001),
        ("limitReached", True),
        ("isolationVerified", True),
    ],
)
def test_reject_raw_fields_and_invalid_counters(key, value):
    data = fixture()
    data[key] = value
    with pytest.raises(ValueError):
        project_proxy_summary(data)


def test_empty_counts_not_a_pass():
    data = fixture()
    data.update(localResponses=0, markerBlocked=0)
    assert project_proxy_summary(data)["isolationVerified"] is False


def test_saturation_is_reported_not_hidden():
    data = fixture()
    data.update(localResponses=99_998, limitReached=True)
    assert project_proxy_summary(data)["limitReached"] is True
