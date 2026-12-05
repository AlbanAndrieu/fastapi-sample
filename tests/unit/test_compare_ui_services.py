"""Contract for the offline H05 Cloud/TrueNAS snapshot comparison."""

import importlib.util
import json
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "compare_ui_services", Path(__file__).parents[2] / "scripts" / "compare-ui-services.py"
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


def test_unexpected_state_breaks_the_sum(tmp_path):
    cloud = _write(tmp_path, "c.json", _snap([("A", "ok"), ("B", "down")]))
    nas = _write(tmp_path, "t.json", _snap([("A", "ok")]))
    assert mod.main([str(cloud), str(nas)]) == 1


def test_invalid_input_exits_2(tmp_path):
    bad = _write(tmp_path, "c.json", {"nope": 1})
    assert mod.main([str(bad), str(bad)]) == 2
