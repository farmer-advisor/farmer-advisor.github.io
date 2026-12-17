"""The Pages snapshot builds, and its demo request matches what the web form would send."""
import json

import build_static_api as b


def test_snapshot_builds(tmp_path):
    assert b.main_cli(["--out", str(tmp_path)]) == 0
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert len(m["sites"]) > 20 and (tmp_path / f"receipts/{m['receiptId']}.json").exists()
    for s in m["sites"][:3]:
        for d in m["weatherDays"]:
            assert (tmp_path / f"explorer/weather/{s['slug']}-{d}.json").exists()
    assert json.loads((tmp_path / "explorer/soil/outside.json").read_text())["status"] == "out_of_coverage"
    assert json.loads((tmp_path / "advisor/recommend.json").read_text())["status"] == "ok"


def test_demo_request_mirrors_the_form():
    req = b.to_request(b.demo_draft(b.date(2026, 7, 10)))
    assert req["config"]["irrigation"]["applicationRate"] == {"value": 2, "unit": "mm/h"}
    assert "efficiencyPct" not in req["config"]["irrigation"] and req["config"]["soil"] == {"shallowWaterTable": False}
