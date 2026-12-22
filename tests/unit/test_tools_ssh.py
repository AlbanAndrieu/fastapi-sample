"""Contrat de nabla/tools/ssh.py : import sans effet de bord, chemin de clé développé."""

import importlib
import os

import pytest

import nabla.tools.ssh as ssh_tool


@pytest.fixture
def ssh_module(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    calls = []
    module = importlib.reload(ssh_tool)
    monkeypatch.setattr(module, "call", lambda *a, **k: calls.append(("call", a)))
    monkeypatch.setattr(module.subprocess, "run", lambda args, **k: calls.append(("run", args)))
    return module, calls, tmp_path


def test_import_has_no_side_effect(ssh_module):
    _, calls, _ = ssh_module
    assert calls == []


def test_key_path_is_expanded(ssh_module):
    module, _, home = ssh_module
    assert module.KEY_PATH == os.path.join(str(home), ".ssh", "id_ed25519")


def test_existing_key_is_checked(ssh_module):
    module, calls, home = ssh_module
    (home / ".ssh").mkdir()
    (home / ".ssh" / "id_ed25519").write_text("x")
    module.main()
    assert ("run", ["ssh-keygen", "-y", "-f", module.KEY_PATH]) in calls


def test_missing_key_is_not_checked(ssh_module):
    module, calls, _ = ssh_module
    module.main()
    assert not [c for c in calls if c[0] == "run"]
