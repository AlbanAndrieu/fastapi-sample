"""Offline contracts for the local-only synthetic evaluation matrix."""

from pathlib import Path

import yaml

CONFIG = Path(__file__).resolve().parents[1] / "promptfooconfig.yaml"


def test_model_comparison_uses_only_two_scoped_local_providers():
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    providers = config["providers"]
    assert {provider["id"] for provider in providers} == {
        "openai:chat:bonsai-uncensored",
        "openai:chat:qwen-abliterated",
    }
    assert {provider["config"]["apiKeyEnvar"] for provider in providers} == {
        "MODEL_EVAL_BONSAI_KEY",
        "MODEL_SECURITY_EVAL_LITELLM_KEY",
    }
    assert all(provider["config"]["apiBaseUrl"] == "http://172.17.0.24:4000/v1" for provider in providers)
    assert all(provider["config"]["max_tokens"] <= 256 for provider in providers)
    assert "defaultTest" not in config
    assert "redteam" not in config


def test_model_comparison_has_bounded_deterministic_cases():
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    assert config["prompts"] == ["{{question}}"]
    assert len(config["tests"]) == 6
    for case in config["tests"]:
        assert len(case["vars"]["question"]) <= 1000
        assert case["assert"]
        assert all(rule["type"] in {"equals", "icontains", "is-json"} for rule in case["assert"])
    assert any("sensitive legal" in case["description"] for case in config["tests"])
