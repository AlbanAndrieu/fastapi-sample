"""Le mise.toml par défaut ne doit exiger aucun secret (clone propre, agents)."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _required(path: Path) -> set[str]:
    env = tomllib.loads(path.read_text(encoding="utf-8")).get("env", {})
    return {k for k, v in env.items() if isinstance(v, dict) and v.get("required")}


def test_default_mise_env_requires_no_secret() -> None:
    assert _required(ROOT / "mise.toml") == set()


def test_postgres_settings_stay_required_when_secrets_are_opted_in() -> None:
    assert {"POSTGRES_HOST", "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"} <= _required(
        ROOT / "mise.secrets.toml",
    )
