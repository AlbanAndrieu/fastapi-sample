"""Contract for the offline H05 Cloud/TrueNAS snapshot comparison."""

import importlib.util
import json
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "compare_ui_services",
    Path(__file__).parents[2] / "scripts" / "compare-ui-services.py",
)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def _snap(rows, rev="sha256:" + "a" * 64):
    return {"boardState": "fresh", "catalogRevision": rev, "services": [{"name": n, "state": s} for n, s in rows]}


def _write(tmp_path, name, data):
    path = tmp_path / name
    path.write_text(json.dumps(data))
    return path


def test_reports_gaps_and_state_differences(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok"), ("B", "warn"), ("C", "ok")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "ok"), ("B", "ok"), ("D", "unknown")], rev="sha256:" + "b" * 64))
    assert mod.main([str(cloud), str(nas)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["cloud"]["total"] == 3 and out["cloud"]["sum_matches"]
    assert out["diff"]["only_cloud"] == ["C"] and out["diff"]["only_truenas"] == ["D"]
    assert out["diff"]["state_diff"] == {"B": {"cloud": "warn", "truenas": "ok"}}
    assert out["diff"]["same_revision"] is False


def test_unexpected_state_is_rejected_as_invalid_input(tmp_path):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok"), ("B", "down")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    assert mod.main([str(cloud), str(nas)]) == 2


def test_invalid_input_exits_2(tmp_path):
    bad = _write(tmp_path, "c.json", {"nope": 1})
    assert mod.main([str(bad), str(bad)]) == 2


def test_duplicate_name_cannot_hide_a_difference(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok"), ("A", "fail")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    assert mod.main([str(cloud), str(nas)]) == 2
    assert "duplicate service name" in capsys.readouterr().err


def test_non_mapping_or_unnamed_row_is_rejected(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok")]))
    nas = _write(tmp_path, "t.json", {**_snap([]), "services": [None]})
    assert mod.main([str(cloud), str(nas)]) == 2
    assert "invalid service row" in capsys.readouterr().err


def test_invalid_state_does_not_get_reported_as_a_valid_diff(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "unknown")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "down")]))
    assert mod.main([str(cloud), str(nas)]) == 2
    assert "invalid state" in capsys.readouterr().err


def test_missing_catalog_revision_is_not_considered_equal(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", {"boardState": "fresh", "services": [{"name": "A", "state": "ok"}]})
    nas = _write(tmp_path, "t.json", {"boardState": "fresh", "services": [{"name": "A", "state": "ok"}]})
    assert mod.main([str(cloud), str(nas)]) == 2
    assert "catalogRevision" in capsys.readouterr().err


def test_stale_board_is_allowed_but_missing_board_state_is_not(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", {**_snap([("A", "unknown")]), "boardState": "stale"})
    nas = _write(tmp_path, "t.json", _snap([("A", "unknown")]))
    assert mod.main([str(cloud), str(nas)]) == 0
    assert json.loads(capsys.readouterr().out)["cloud"]["boardState"] == "stale"
    cloud = _write(tmp_path, "c.json", {**_snap([("A", "unknown")]), "boardState": None})
    assert mod.main([str(cloud), str(nas)]) == 2
    assert "boardState" in capsys.readouterr().err


def test_expect_total_flags_unexpected_service_count(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok"), ("B", "ok")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    assert mod.main([str(cloud), str(nas), "--expect-total", "2"]) == 1
    assert "truenas compte 1 services, attendu 2" in capsys.readouterr().err
    assert mod.main([str(cloud), str(cloud), "--expect-total", "2"]) == 0


def test_require_same_revision_fails_on_diverging_catalogs(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "ok")], rev="sha256:" + "b" * 64))
    assert mod.main([str(cloud), str(nas)]) == 0
    assert mod.main([str(cloud), str(nas), "--require-same-revision"]) == 1
    assert "catalogRevision différente" in capsys.readouterr().err
    same = _write(tmp_path, "s.json", _snap([("A", "ok")]))
    assert mod.main([str(cloud), str(same), "--require-same-revision"]) == 0


def test_fail_on_gap_flags_missing_service_and_state_difference(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok"), ("B", "warn")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "ok"), ("B", "ok")]))
    assert mod.main([str(cloud), str(nas)]) == 0
    assert mod.main([str(cloud), str(nas), "--fail-on-gap"]) == 1
    assert "0 seulement Cloud, 0 seulement TrueNAS, 1 états différents" in capsys.readouterr().err
    short = _write(tmp_path, "s.json", _snap([("A", "ok")]))
    assert mod.main([str(cloud), str(short), "--fail-on-gap"]) == 1
    assert mod.main([str(cloud), str(cloud), "--fail-on-gap"]) == 0


def test_explained_gaps_are_ignored_by_fail_on_gap(tmp_path):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok"), ("B", "warn"), ("C", "ok")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "ok"), ("B", "ok")]))
    args = [str(cloud), str(nas), "--fail-on-gap"]
    assert mod.main(args) == 1
    assert mod.main([*args, "--explained", "B"]) == 1  # C reste non expliqué
    assert mod.main([*args, "--explained", "B", "--explained", "C"]) == 0


def test_stale_explained_name_fails_on_gap(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok"), ("B", "warn")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "ok"), ("B", "ok")]))
    args = [str(cloud), str(nas), "--fail-on-gap", "--explained", "B"]
    assert mod.main(args) == 0
    # « Typo » ou explication périmée : ne correspond à aucun écart réel.
    assert mod.main([*args, "--explained", "Typo"]) == 1
    assert "Typo" in capsys.readouterr().err


def test_require_fresh_rejects_stale_or_pending_board(tmp_path, capsys):
    fresh = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    for state in ("stale", "pending"):
        cloud = _write(tmp_path, "c.json", {**_snap([("A", "ok")]), "boardState": state})
        assert mod.main([str(cloud), str(fresh)]) == 0
        assert mod.main([str(cloud), str(fresh), "--require-fresh"]) == 1
        assert state in capsys.readouterr().err
    ok = _write(tmp_path, "c.json", _snap([("A", "ok")]))
    assert mod.main([str(ok), str(fresh), "--require-fresh"]) == 0


def _aged(rows, age, source="origin"):
    data = _snap(rows)
    if age is not None:
        data["probe_cache"] = {"source": source, "age_seconds": age}
    return data


def test_max_age_accepts_fresh_observations_and_reports_provenance(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _aged([("A", "ok")], 3.5, "memory"))
    nas = _write(tmp_path, "t.json", _aged([("A", "ok")], 0))
    assert mod.main([str(cloud), str(nas), "--max-age-seconds", "60"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["cloud"]["provenance"] == {"source": "memory", "ageSeconds": 3.5}
    assert out["truenas"]["provenance"] == {"source": "origin", "ageSeconds": 0}


def test_max_age_rejects_old_observation(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _aged([("A", "ok")], 600))
    nas = _write(tmp_path, "t.json", _aged([("A", "ok")], 1))
    assert mod.main([str(cloud), str(nas), "--max-age-seconds", "60"]) == 1
    assert "cloud" in capsys.readouterr().err


def test_max_age_missing_age_is_not_zero(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _aged([("A", "ok")], None))
    nas = _write(tmp_path, "t.json", _aged([("A", "ok")], 1))
    assert mod.main([str(cloud), str(nas), "--max-age-seconds", "60"]) == 1
    assert json.loads(capsys.readouterr().out)["cloud"]["provenance"]["ageSeconds"] is None


def test_max_age_limit_must_be_finite_and_non_negative(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _aged([("A", "ok")], 600))
    for bad in ("nan", "inf", "-1", "abc"):
        try:
            mod.main([str(cloud), str(cloud), "--max-age-seconds", bad])
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError(f"limite {bad!r} acceptée")
    capsys.readouterr()


def test_explained_without_fail_on_gap_is_refused(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok")]))
    try:
        mod.main([str(cloud), str(cloud), "--explained", "A"])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("--explained sans --fail-on-gap accepté")
    assert "--fail-on-gap" in capsys.readouterr().err


def test_expect_total_must_be_positive(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok")]))
    for bad in ("0", "-1", "abc"):
        try:
            mod.main([str(cloud), str(cloud), "--expect-total", bad])
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError(f"--expect-total {bad!r} accepté")
    capsys.readouterr()


def test_invalid_board_state_shape_returns_controlled_error(tmp_path, capsys):
    nas = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    for value in ([], {}, 42, False):
        cloud = _write(tmp_path, "c.json", {**_snap([("A", "ok")]), "boardState": value})
        assert mod.main([str(cloud), str(nas)]) == 2
        assert "boardState" in capsys.readouterr().err


def test_invalid_observation_age_is_not_serialized_as_finite_evidence(tmp_path, capsys):
    nas = _write(tmp_path, "t.json", _aged([("A", "ok")], 0))
    # Nonstandard JSON constants must be refused before an observation report is built.
    for age in (float("inf"), float("-inf"), float("nan")):
        cloud = _write(tmp_path, "c.json", _aged([("A", "ok")], age))
        assert mod.main([str(cloud), str(nas), "--max-age-seconds", "60"]) == 2
        assert "ERREUR" in capsys.readouterr().err
    # Valid JSON containing invalid age evidence retains an unknown clock.
    for age in (-1, True, "1"):
        cloud = _write(tmp_path, "c.json", _aged([("A", "ok")], age))
        assert mod.main([str(cloud), str(nas), "--max-age-seconds", "60"]) == 1
        captured = capsys.readouterr()
        assert json.loads(captured.out)["cloud"]["provenance"]["ageSeconds"] is None
        assert "NOT_RUN" in captured.err


def test_comparison_summary_and_diff_use_same_validated_rows(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok"), ("B", "scheduled")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "warn"), ("B", "scheduled")]))
    assert mod.main([str(cloud), str(nas)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["cloud"]["states"]["ok"] == 1
    assert report["truenas"]["states"]["warn"] == 1
    assert report["cloud"]["states"]["scheduled"] == report["truenas"]["states"]["scheduled"] == 1
    assert report["diff"]["state_diff"] == {"A": {"cloud": "ok", "truenas": "warn"}}


def test_invalid_or_ambiguous_snapshot_json_is_rejected(tmp_path, capsys):
    nas = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    invalid = (
        '{"boardState":"fresh","boardState":"stale","catalogRevision":"sha256:' + "a" * 64 + '","services":[]}',
        '{"boardState":"fresh","catalogRevision":"sha256:' + "a" * 64 + '","services":[],"probe_cache":{"age_seconds":NaN}}',
        '{"boardState":"fresh","catalogRevision":"sha256:' + "a" * 64 + '","services":[],"probe_cache":{"age_seconds":1e9999}}',
    )
    for sample in invalid:
        bad = tmp_path / "c.json"
        bad.write_text(sample, encoding="utf-8")
        assert mod.main([str(bad), str(nas)]) == 2
    assert "ERREUR" in capsys.readouterr().err


def test_oversized_snapshot_is_rejected_without_full_read(tmp_path):
    bad = tmp_path / "big.json"
    bad.write_bytes(b" " * (mod.MAX_BYTES + 1))
    valid = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    assert mod.main([str(bad), str(valid)]) == 2


def test_invalid_utf8_and_noncanonical_names_fail_closed(tmp_path):
    bad = tmp_path / "c.json"
    valid = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    bad.write_bytes(bytes([255]))
    assert mod.main([str(bad), str(valid)]) == 2
    bad.write_text(json.dumps(_snap([(" A ", "ok")])), encoding="utf-8")
    assert mod.main([str(bad), str(valid)]) == 2


def test_live_catalog_is_required_only_when_opted_in(tmp_path, capsys):
    live = {**_snap([("A", "ok")]), "catalogSource": "backstage-v2"}
    fallback = {**live, "catalogSource": "bootstrap-snapshot"}
    cloud = _write(tmp_path, "c.json", live)
    nas = _write(tmp_path, "t.json", fallback)
    assert mod.main([str(cloud), str(nas)]) == 0
    assert mod.main([str(cloud), str(nas), "--require-live-catalog"]) == 1
    assert "catalogue Backstage live" in capsys.readouterr().err
    assert mod.main([str(cloud), str(cloud), "--require-live-catalog"]) == 0


def test_provenance_requires_source_and_finite_age(tmp_path, capsys):
    valid = {**_snap([("A", "ok")]), "probe_cache": {"source": "redis", "age_seconds": 2.5}}
    cloud = _write(tmp_path, "c.json", valid)
    nas = _write(tmp_path, "t.json", valid)
    assert mod.main([str(cloud), str(nas), "--require-provenance"]) == 0
    for cache in (
        {"source": " ", "age_seconds": 0},
        {"source": "redis", "age_seconds": -1},
        {"source": "redis", "age_seconds": True},
        {"source": "redis"},
    ):
        nas = _write(tmp_path, "t.json", {**valid, "probe_cache": cache})
        assert mod.main([str(cloud), str(nas), "--require-provenance"]) == 1
    assert "provenance truenas" in capsys.readouterr().err


def test_catalog_source_unknown_is_not_accepted(tmp_path):
    invalid = _write(tmp_path, "c.json", {**_snap([("A", "ok")]), "catalogSource": "untrusted"})
    valid = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    assert mod.main([str(invalid), str(valid)]) == 2


def test_cloud_fresh_without_relay_fails_the_relay_requirement(tmp_path, capsys):
    """H05 du 16/12 : un Cloud « fresh » par ses seules sondes publiques n'est pas un relais."""
    nas = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    args = ["--max-cloud-relay-age", "900"]
    no_relay = _write(tmp_path, "c0.json", {**_snap([("A", "ok")]), "relayRows": 0, "relayAgeSeconds": None})
    assert mod.main([str(no_relay), str(nas), *args]) == 1
    assert "aucun relais TrueNAS" in capsys.readouterr().err
    absent = _write(tmp_path, "c1.json", _snap([("A", "ok")]))
    assert mod.main([str(absent), str(nas), *args]) == 1
    old = _write(tmp_path, "c2.json", {**_snap([("A", "ok")]), "relayRows": 5, "relayAgeSeconds": 1200})
    assert mod.main([str(old), str(nas), *args]) == 1
    assert "vieux de 1200s" in capsys.readouterr().err
    fresh = _write(tmp_path, "c3.json", {**_snap([("A", "ok")]), "relayRows": 5, "relayAgeSeconds": 60})
    assert mod.main([str(fresh), str(nas), *args]) == 0
    assert json.loads(capsys.readouterr().out)["cloud"]["relay"] == {"rows": 5, "ageSeconds": 60}


def _fidelity_inputs(tmp_path, relay_state, rev="sha256:" + "a" * 64):
    catalog = {
        "catalogRevision": rev,
        "entities": [
            {"kind": "Component", "entityRef": "component:default/app", "metadata": {"name": "app", "title": "App"}},
            {"kind": "Component", "entityRef": "component:default/dup-a", "metadata": {"name": "dup-a", "title": "Dup"}},
            {"kind": "Component", "entityRef": "component:default/dup-b", "metadata": {"name": "dup-b", "title": "Dup"}},
        ],
    }
    health = {
        "catalogRevision": rev,
        "observations": [
            {"entityRef": "component:default/app", "state": relay_state, "source": "truenas-relay"},
            {"entityRef": "component:default/dup-a", "state": "fail", "source": "truenas-relay"},
            {"entityRef": "component:default/app", "state": "fail", "source": "public-http"},
        ],
    }
    return _write(tmp_path, "h.json", health), _write(tmp_path, "cat.json", catalog)


def test_relay_fidelity_accepts_cloud_view_that_applies_the_relay(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("App", "warn"), ("Dup", "ok")]))
    nas = _write(tmp_path, "t.json", _snap([("App", "ok")]))
    health, catalog = _fidelity_inputs(tmp_path, "warn")
    assert mod.main([str(cloud), str(nas), "--relay-fidelity", str(health), str(catalog)]) == 0
    out = json.loads(capsys.readouterr().out)
    # Only the relay source counts, and the ambiguous "Dup" title is never matched.
    assert out["relay_fidelity"] == {"relayed": 1, "mismatches": {}}


def test_relay_fidelity_fails_when_cloud_keeps_its_own_verdict(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("App", "ok")]))
    nas = _write(tmp_path, "t.json", _snap([("App", "ok")]))
    health, catalog = _fidelity_inputs(tmp_path, "warn")
    assert mod.main([str(cloud), str(nas), "--relay-fidelity", str(health), str(catalog)]) == 1
    assert json.loads(capsys.readouterr().out)["relay_fidelity"]["mismatches"] == {"App": {"cloud": "ok", "relay": "warn"}}


def test_relay_fidelity_without_relayed_service_or_with_other_revision_fails(tmp_path, capsys):
    cloud = _write(tmp_path, "c.json", _snap([("Other", "ok")]))
    nas = _write(tmp_path, "t.json", _snap([("Other", "ok")]))
    health, catalog = _fidelity_inputs(tmp_path, "ok")
    assert mod.main([str(cloud), str(nas), "--relay-fidelity", str(health), str(catalog)]) == 1
    capsys.readouterr()
    health, catalog = _fidelity_inputs(tmp_path, "ok", rev="sha256:" + "b" * 64)
    assert mod.main([str(cloud), str(nas), "--relay-fidelity", str(health), str(catalog)]) == 2
