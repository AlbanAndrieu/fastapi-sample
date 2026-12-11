"""Shared private-file reader regressions; no network, server or scanner."""

import json
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
FILES = runpy.run_path(str(ROOT / "nabla/api/private_evidence_file.py"))


class PrivateEvidenceFileTests(unittest.TestCase):
    def test_digest_and_valid_private_json(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.json"
            path.write_text('{"status":"observed"}', encoding="utf-8")
            path.chmod(0o600)
            data, digest = FILES["read_private_json"](path, 512)
            self.assertEqual(data, {"status": "observed"})
            self.assertEqual(len(digest), 64)

    def test_missing_and_relative_path_never_accepted(self):
        with tempfile.TemporaryDirectory() as folder:
            missing = Path(folder) / "missing.json"
            with self.assertRaises(FileNotFoundError):
                FILES["read_private_json"](missing, 512)
            with self.assertRaises(ValueError):
                FILES["read_private_json"](Path("relative.json"), 512)

    def test_public_and_group_readable_files_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.json"
            path.write_text("{}", encoding="utf-8")
            for mode in (0o644, 0o640, 0o600):
                path.chmod(mode)
                if mode == 0o600:
                    self.assertEqual(FILES["read_private_json"](path, 512)[0], {})
                else:
                    with self.assertRaises(ValueError):
                        FILES["read_private_json"](path, 512)

    def test_parent_permissions_and_symlinks_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "sample.json"
            path.write_text("{}", encoding="utf-8")
            path.chmod(0o600)
            alias = root / "link.json"
            alias.symlink_to(path)
            with self.assertRaises(OSError):
                FILES["read_private_json"](alias, 512)
            root.chmod(0o770)
            with self.assertRaises(ValueError):
                FILES["read_private_json"](path, 512)
            root.chmod(0o700)

    def test_duplicate_keys_nonfinite_and_oversize_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.json"
            path.chmod(0o600) if path.exists() else None
            for raw in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}'):
                path.write_text(raw, encoding="utf-8")
                path.chmod(0o600)
                with self.assertRaises(ValueError):
                    FILES["read_private_json"](path, 512)
            path.write_text(json.dumps({"large": "A" * 800}), encoding="utf-8")
            with self.assertRaises(ValueError):
                FILES["read_private_json"](path, 512)

    def test_hardlinked_file_and_expired_receipt_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.json"
            path.write_text("{}", encoding="utf-8")
            path.chmod(0o600)
            link = path.with_name("hardlink.json")
            link.hardlink_to(path)
            with self.assertRaises(ValueError):
                FILES["read_private_json"](path, 512)
            link.unlink()
            os.utime(path, (1, 1))
            with self.assertRaises(FILES["StaleEvidenceError"]):
                FILES["read_private_json"](
                    path, 512, max_age_seconds=48 * 3600
                )
            # Crypto uses generated_at, not mtime, as its 24h policy.
            self.assertEqual(FILES["read_private_json"](path, 512)[0], {})

    def test_changes_during_read_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.json"
            path.write_text('{"x":1}', encoding="utf-8")
            path.chmod(0o600)
            original = os.fstat
            calls = 0

            def mutate(fd):
                nonlocal calls
                calls += 1
                if calls == 2:
                    info = path.stat()
                    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + 1000))
                return original(fd)

            with patch.object(os, "fstat", side_effect=mutate):
                with self.assertRaises(ValueError):
                    FILES["read_private_json"](path, 512)
            self.assertGreaterEqual(calls, 2)


if __name__ == "__main__":
    unittest.main()
