"""FastAPI roadmap only tracks unreconciled acceptance, not completed code work."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_active_roadmap_is_short_acceptance_backlog_not_legacy_history() -> None:
    text = (ROOT / "docs/engineering-roadmap.md").read_text(encoding="utf-8")
    assert text.startswith("# Roadmap active")
    assert "28 novembre 2026" in text
    assert "## P0 —" in text and "## P1 —" in text and "## P2 —" in text
    assert len(text.encode("utf-8")) < 16000
    for marker in (
        "H05",
        "H17",
        "F03/F09",
        "F11",
        "F16",
        "F10",
        "F07",
        "RoutePolicy",
        "NOT_RUN",
        "ACCEPTED",
        "catalogRevision",
        "engineering-backlog.md",
        "runbooks/freshrss-ai-publication.md",
        "roadmap-portfolio.md",
        "64462bf225706dda86ad759b535aa1c9c6e4ff9e",
    ):
        assert marker in text
    assert text.index("H05") < text.index("H17")
    assert text.count("## P0 —") == 1
    assert text.count("## P1 —") == 1
    assert text.count("## P2 —") == 1


def test_archived_snapshot_is_pinned_to_previous_commit() -> None:
    archive = (ROOT / "docs/archive/2026-11-13-roadmap-reconciliation.md").read_text(encoding="utf-8")
    assert "dd44c23c9ad365d06ef60b6b326633769b3f2311" in archive
    assert "aucune procédure à relancer" in archive
    assert "E01, E07" in archive and "E14" in archive
