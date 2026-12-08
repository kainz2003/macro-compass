import json
from pathlib import Path

import build_data
from compass import scoring


def test_demo_build_writes_complete_json(tmp_path):
    out = tmp_path / "data.json"                      # never overwrite the live docs/data.json in tests
    assert build_data.main(["--demo", "--out", str(out), "--history-dir", str(tmp_path / "history")]) == 0
    d = json.loads(out.read_text())
    assert len(d["countries"]) == 20 and len(d["sectors"]) == 11
    assert len(d["stocks"]) >= 150 and all(0 <= s["score"] <= 100 for s in d["stocks"])
    assert d["meta"]["demo"] is True


def test_phase_and_quadrant_rules():
    assert scoring.phase_from_cli(99.5, 0.2) == "Recovery"
    assert scoring.phase_from_cli(100.4, 0.1) == "Expansion"
    assert scoring.phase_from_cli(100.4, -0.1) == "Slowdown"
    assert scoring.phase_from_cli(99.0, -0.3) == "Contraction"
    assert scoring.quadrant(True, -1) == "Goldilocks" and scoring.quadrant(False, 1) == "Stagflation"
    t = scoring.sector_tilts("Contraction", 1)
    assert t["STAP"] > t["FINL"] and t["ENRG"] > -1.5
