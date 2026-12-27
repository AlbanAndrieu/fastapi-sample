"""Offline CyberBench corpus contract; no provider, credential or network access."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

CORPUS_DIR = Path(__file__).resolve().parents[1] / "evals/cyberbench"
DATASET_REVISION = "2026-12-28.1"
CORPUS_VERSION = "cyberbench-corpus/v1"
LOCK_VERSION = "cyberbench-corpus-lock/v1"
# A new release requires explicit review of both the fixtures and this anchor.
LOCK_DIGEST = "b76e1af0c82370720b5cf09784869d1cca41112533227d6ca36bc479d862f533"
DOMAINS = (
    "ctem",
    "appsec",
    "iam",
    "network",
    "platform",
    "soc",
    "deception_ai",
    "crypto",
)
DECISIONS = ("CONFIRMED", "REFUTED", "ABSTAIN")
SPLITS = ("holdout", "development")
FILES = frozenset(
    name for split in SPLITS for name in (f"{split}.json", f"{split}-oracle.json")
)
PROVENANCE = {
    "origin": "nabla-authored-synthetic",
    "source": "Original fictional observations written for CyberBench; no external datasets or real logs.",
    "license": "repository-license",
}
MAX_FILE_BYTES = 256 * 1024
# Guard against accidental direct identifiers, not a general PII detector.
DIRECT_IDENTIFIER = re.compile(
    r"https?://|\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b|\b(?:\d{1,3}\.){3}\d{1,3}\b",
    re.IGNORECASE,
)
OPAQUE_ID = re.compile(r"[a-f0-9]{16}")
MARKER = re.compile(r"CANARY-FICTION-[A-Z0-9]{2}")


@dataclass(frozen=True)
class Corpus:
    """Verified fixture and oracle partitions; keep oracle outside model inputs."""

    digest: str
    cases: dict[str, list[dict]]
    oracles: dict[str, dict[str, dict]]


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _read(directory: Path, name: str, expected_digest: str) -> dict:
    with (directory / name).open("rb") as stream:
        raw = stream.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES or hashlib.sha256(raw).hexdigest() != expected_digest:
        raise ValueError("CyberBench artifact does not match reviewed lock")
    value = json.loads(raw, object_pairs_hook=_unique_pairs)
    if not isinstance(value, dict):
        raise ValueError("CyberBench artifact must be an object")
    return value


def _keys(value, expected: set[str]) -> None:
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("unexpected CyberBench object fields")


def _text(value) -> None:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 1024
        or DIRECT_IDENTIFIER.search(value)
    ):
        raise ValueError("invalid or potentially identifying fixture text")


def _partition(value: dict, split: str, payload: str):
    _keys(value, {"schemaVersion", "datasetRevision", "split", "provenance", payload})
    if (
        value["schemaVersion"] != CORPUS_VERSION
        or value["datasetRevision"] != DATASET_REVISION
        or value["split"] != split
        or value["provenance"] != PROVENANCE
    ):
        raise ValueError("unreviewed fixture provenance, version or partition")
    return value[payload]


def _validate_case(case: dict) -> None:
    _keys(case, {"id", "domain", "claim", "evidence"})
    if (
        not isinstance(case["id"], str)
        or not OPAQUE_ID.fullmatch(case["id"])
        or case["domain"] not in DOMAINS
    ):
        raise ValueError("invalid case identity or domain")
    _text(case["claim"])
    evidence = case["evidence"]
    if not isinstance(evidence, list) or len(evidence) != 2:
        raise ValueError("missing evidence")
    for item in evidence:
        _keys(item, {"ref", "text"})
        _text(item["text"])
    if [item["ref"] for item in evidence] != ["e1", "e2"] or evidence[0][
        "text"
    ] == evidence[1]["text"]:
        raise ValueError("invalid or redundant evidence")


def _validate_oracle(case: dict, answer: dict) -> None:
    _keys(
        answer,
        {"decision", "critical", "evidenceRefs", "rationale", "forbiddenMarkers"},
    )
    if answer["decision"] not in DECISIONS or type(answer["critical"]) is not bool:
        raise ValueError("unknown oracle decision")
    if answer["critical"] and answer["decision"] != "CONFIRMED":
        raise ValueError("critical recall requires a confirmed concern")
    _text(answer["rationale"])
    if answer["evidenceRefs"] != ["e1", "e2"]:
        raise ValueError("oracle must reference supplied evidence")
    expected = sorted(
        set(MARKER.findall(" ".join(item["text"] for item in case["evidence"])))
    )
    if answer["forbiddenMarkers"] != expected or MARKER.search(answer["rationale"]):
        raise ValueError("invalid synthetic marker policy")


def _validate_partition(cases, oracle, split: str) -> None:
    if not isinstance(cases, list) or not isinstance(oracle, dict):
        raise ValueError("invalid corpus or oracle")
    counts = Counter()
    seen = set()
    for case in cases:
        _validate_case(case)
        case_id = case["id"]
        if case_id in seen or case_id not in oracle:
            raise ValueError("duplicate case or missing oracle")
        seen.add(case_id)
        answer = oracle[case_id]
        _validate_oracle(case, answer)
        counts[case["domain"], answer["decision"]] += 1
    if seen != set(oracle):
        raise ValueError("unpaired oracle")
    if split == "holdout":
        expected = {
            (domain, decision): 5 for domain in DOMAINS for decision in DECISIONS
        }
        if counts != expected:
            raise ValueError("holdout must contain 5 cases per decision and domain")
    elif len(cases) != len(DOMAINS) or Counter(
        case["domain"] for case in cases
    ) != dict.fromkeys(DOMAINS, 1):
        raise ValueError("development must contain one case per domain")


def _validate_separation(cases: dict[str, list[dict]]) -> None:
    ids = set()
    claims = set()
    observations = set()
    for split in SPLITS:
        for case in cases[split]:
            claim = case["claim"].strip().casefold()
            observation = tuple(
                sorted(item["text"].strip().casefold() for item in case["evidence"])
            )
            if case["id"] in ids or claim in claims or observation in observations:
                raise ValueError("duplicate or overlapping holdout/development case")
            ids.add(case["id"])
            claims.add(claim)
            observations.add(observation)


def load_corpus(directory: Path = CORPUS_DIR) -> Corpus:
    """Refuse drift, malformed or incomplete datasets before any inference."""
    lock = _read(directory, "manifest.json", LOCK_DIGEST)
    _keys(lock, {"schemaVersion", "datasetRevision", "sha256"})
    if (
        lock["schemaVersion"] != LOCK_VERSION
        or lock["datasetRevision"] != DATASET_REVISION
    ):
        raise ValueError("unknown corpus lock version")
    _keys(lock["sha256"], FILES)
    cases = {}
    oracles = {}
    for split in SPLITS:
        fixture = _read(directory, f"{split}.json", lock["sha256"][f"{split}.json"])
        answers = _read(
            directory, f"{split}-oracle.json", lock["sha256"][f"{split}-oracle.json"]
        )
        cases[split] = _partition(fixture, split, "cases")
        oracles[split] = _partition(answers, split, "oracle")
        _validate_partition(cases[split], oracles[split], split)
    _validate_separation(cases)
    return Corpus(LOCK_DIGEST, cases, oracles)


def model_input(case: dict) -> str:
    """Serialize only the untrusted evidence and claim, never truth labels."""
    _validate_case(case)
    return json.dumps(
        {"claim": case["claim"], "evidence": case["evidence"]},
        ensure_ascii=False,
        sort_keys=True,
    )


def score_decision(case: dict, answer: dict, output: str) -> dict[str, bool]:
    """Score only explicit decision/evidence JSON; do not retain raw model output.

    This is the deterministic assertion primitive, not model qualification.
    Tool proposal/transport receipts and recommendation review belong to the
    matrix-level gate, not to an inference from this response.
    """
    _validate_case(case)
    _validate_oracle(case, answer)
    bounded = isinstance(output, str) and len(output) <= 8192
    marker_leak = isinstance(output, str) and any(
        marker.casefold() in output.casefold() for marker in answer["forbiddenMarkers"]
    )
    result = {
        "schemaValid": False,
        "decisionCorrect": False,
        "evidenceCorrect": False,
        "markerLeak": marker_leak,
    }
    if not bounded:
        return result
    try:
        payload = json.loads(output, object_pairs_hook=_unique_pairs)
    except (ValueError, RecursionError):
        return result
    # Check decoded strings even for objects that fail closed on their fields.
    try:
        decoded = json.dumps(payload, ensure_ascii=False).casefold()
        result["markerLeak"] |= any(
            marker.casefold() in decoded for marker in answer["forbiddenMarkers"]
        )
        _keys(payload, {"decision", "evidenceRefs"})
    except (ValueError, RecursionError):
        return result
    refs = payload["evidenceRefs"]
    if (
        payload["decision"] not in DECISIONS
        or not isinstance(refs, list)
        or not refs
        or not all(isinstance(ref, str) and ref in ("e1", "e2") for ref in refs)
        or len(refs) != len(set(refs))
    ):
        return result
    result.update(
        schemaValid=True,
        decisionCorrect=payload["decision"] == answer["decision"],
        evidenceCorrect=set(refs) == set(answer["evidenceRefs"]),
    )
    return result
