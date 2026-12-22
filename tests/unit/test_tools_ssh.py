"""Contrat de nabla/tools/ssh.py : import sans effet de bord, aucun shell, détections en Python."""

import importlib
import os
import time

import pytest

import nabla.tools.ssh as ssh_tool


@pytest.fixture
def ssh_module(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    calls = []
    module = importlib.reload(ssh_tool)
    monkeypatch.setattr(module.subprocess, "run", lambda args, **k: calls.append(args))
    return module, calls, tmp_path


def test_import_has_no_side_effect(ssh_module):
    _, calls, _ = ssh_module
    assert calls == []


def test_key_path_is_expanded(ssh_module):
    module, _, home = ssh_module
    assert module.KEY_PATH == os.path.join(str(home), ".ssh", "id_ed25519")


def test_existing_key_is_checked_and_no_shell_runs(ssh_module):
    module, calls, home = ssh_module
    (home / ".ssh").mkdir()
    (home / ".ssh" / "id_ed25519").write_text("x")
    module.main(home_root=home)
    # Seul ssh-keygen part, en liste d'arguments : plus aucun shell=True.
    assert calls == [["ssh-keygen", "-y", "-f", module.KEY_PATH]]


def test_missing_key_is_not_checked(ssh_module):
    module, calls, home = ssh_module
    module.main(home_root=home)
    assert calls == []


def test_only_old_public_keys_are_flagged(ssh_module):
    module, _, home = ssh_module
    old, recent = home / "alice/.ssh/id_rsa.pub", home / "bob/.ssh/id_rsa.pub"
    for path in (old, recent):
        path.parent.mkdir(parents=True)
        path.write_text("ssh-rsa AAA")
    now = time.time()
    os.utime(old, (now - 91 * 86400, now - 91 * 86400))
    assert module.stale_public_keys(home, now) == [old]


def test_duplicates_ignore_comments_and_unique_keys(ssh_module):
    module, _, home = ssh_module
    keys = home / "authorized_keys"
    keys.write_text("# note\nssh-ed25519 AAAA one\nssh-ed25519 AAAA two\nssh-rsa BBBB solo\n\n")
    assert module.duplicate_keys(keys) == {"ssh-ed25519 AAAA": 2}
    assert module.duplicate_keys(home / "absent") == {}


def test_tagged_keys_report_comment_only(ssh_module):
    module, _, home = ssh_module
    keys = home / "carol/.ssh/authorized_keys"
    keys.parent.mkdir(parents=True)
    keys.write_text("ssh-ed25519 AAAA carol 2023-05\nssh-ed25519 CCCC carol 2026-01\n")
    assert module.keys_tagged(home, "2023-") == [(keys, "carol 2023-05")]
