"""ssh-keygen ne doit jamais passer par un shell (CodeQL py/shell-command-constructed-from-input)."""

import importlib.util
from pathlib import Path

# Chargement direct : ccds/__init__.py exige les métadonnées du template cookiecutter.
_SPEC = importlib.util.spec_from_file_location(
    "configure_ssh",
    Path(__file__).resolve().parents[2] / "ccds/hook_utils/configure_ssh.py",
)
configure_ssh = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(configure_ssh)


def test_comment_is_passed_as_one_argv_item_without_shell(monkeypatch, tmp_path):
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        (tmp_path / "id").write_text("k")
        (tmp_path / "id.pub").write_text("k")

    monkeypatch.setattr(configure_ssh.subprocess, "run", fake_run)
    hostile = "x'; touch pwned; echo '"

    assert configure_ssh.generate_personal_ssh_keys(tmp_path, "id", hostile)

    args, kwargs = calls[0]
    assert kwargs.get("shell", False) is False
    assert args == ["ssh-keygen", "-t", "ed25519", "-f", str(tmp_path / "id"), "-C", hostile, "-N", ""]
