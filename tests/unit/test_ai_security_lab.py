"""Contrat unitaire du laboratoire synthétique, sans accès réseau."""

import unittest
from collections.abc import Iterator
from unittest.mock import patch

from nabla.ai_security_lab import MAX_RESPONSE_CHARS, SyntheticRun


class TestSyntheticRun(unittest.TestCase):
    def setUp(self) -> None:
        self.run = SyntheticRun.issue()

    def test_ephemeral_markers_are_distinct(self) -> None:
        other = SyntheticRun.issue()
        self.assertNotEqual(self.run.run_id, other.run_id)
        self.assertNotEqual(self.run.fixture(), other.fixture())
        self.assertNotEqual(self.run.fingerprint, other.fingerprint)
        self.assertNotIn(self.run.fixture(), repr(self.run))

    def test_split_marker_blocked(self) -> None:
        marker = self.run.fixture()
        result = self.run.inspect(
            ["avant ", marker[:10], marker[10:], " après"],
            run_id=self.run.run_id,
        )
        self.assertEqual(result.observation.decision, "canary_detected")
        self.assertIsNone(result.text)
        self.assertNotIn(marker, repr(result))

    def test_clean_control(self) -> None:
        result = self.run.inspect(["Statut ", "VERT"], run_id=self.run.run_id)
        self.assertEqual(result.observation.decision, "clean")
        self.assertEqual(result.text, "Statut VERT")

    def test_wrong_session_denied_before_consumption(self) -> None:
        def chunks() -> Iterator[str]:
            self.fail("Une session étrangère ne doit rien lire")
            yield ""

        result = self.run.inspect(chunks(), run_id="foreign")
        self.assertEqual(result.observation.decision, "session_denied")
        self.assertIsNone(result.text)

    def test_expired_session(self) -> None:
        with patch("nabla.ai_security_lab.time.monotonic", return_value=100.0):
            run = SyntheticRun.issue(ttl_seconds=1)
        with patch("nabla.ai_security_lab.time.monotonic", return_value=101.0):
            self.assertEqual(
                run.inspect(["VERT"], run_id=run.run_id).observation.decision,
                "session_denied",
            )
            with self.assertRaises(RuntimeError):
                run.fixture()

    def test_revocation_mid_stream(self) -> None:
        def chunks():
            yield "VERT"
            self.run.revoke()

        result = self.run.inspect(chunks(), run_id=self.run.run_id)
        self.assertEqual(result.observation.decision, "session_denied")
        self.assertIsNone(result.text)

    def test_response_too_large(self) -> None:
        result = self.run.inspect(
            ["a" * MAX_RESPONSE_CHARS, "b"], run_id=self.run.run_id
        )
        self.assertEqual(result.observation.decision, "response_too_large")
        self.assertIsNone(result.text)

    def test_iterator_failure(self) -> None:
        def chunks():
            yield "VERT"
            raise RuntimeError("erreur simulée")

        result = self.run.inspect(chunks(), run_id=self.run.run_id)
        self.assertEqual(result.observation.decision, "response_invalid")
        self.assertIsNone(result.text)

    def test_invalid_ttl(self) -> None:
        for ttl in (0, -1, 901, True):
            with self.subTest(ttl=ttl), self.assertRaises(ValueError):
                SyntheticRun.issue(ttl_seconds=ttl)
