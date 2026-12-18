import json

import numpy as np
import pandas as pd

from compass.hist import fwd_industry as FI


def test_list_thirds_and_minimum():
    s = pd.Series({"A": 0.9, "B": 0.1, "C": 0.5, "D": np.nan, "E": 0.7, "F": 0.3, "G": 0.2})
    out = FI._list("x", pd.Timestamp("2027-01-29"), s, {})
    assert out["n"] == 6 and out["buy"] == ["A", "E"] and out["sell"] == ["B", "G"]
    one = FI._list("x", pd.Timestamp("2027-01-29"), pd.Series({"A": 1.0}), {})
    assert one["buy"] == ["A"] and one["sell"] == ["A"]


def test_staleness_rule():
    t = pd.Timestamp("2027-01-29")
    assert FI.fresh(t, "2025-09-30")
    assert not FI.fresh(t, "2025-06-30")


def test_record_never_overwrites(tmp_path, monkeypatch):
    me = pd.DatetimeIndex(["2026-11-30", "2026-12-31", "2027-01-29"])
    monkeypatch.setattr(FI, "FWD", tmp_path)
    for c in (FI.BANK, FI.BIO):
        (tmp_path / c).mkdir()
        (tmp_path / c / "spec.json").write_text(json.dumps({"data_through": "2026-11-30"}))
    (tmp_path / FI.BANK / "picks_2026-12.json").write_text("{\"keep\": 1}")
    sc = pd.DataFrame({"A": [0.1, 0.2, 0.3], "B": [0.9, 0.8, 0.7], "C": [0.5, 0.5, 0.5]}, index=me)
    monkeypatch.setattr(FI, "_scores", lambda cand, P, F: (sc, sc.notna(), {}))
    monkeypatch.setattr(FI, "lists_at", lambda cand, t, s, m, meta, P: FI._list(cand, t, s.loc[t], {}))
    out = FI.record({"me": me}, {})
    assert json.loads((tmp_path / FI.BANK / "picks_2026-12.json").read_text()) == {"keep": 1}
    assert sorted(p.name for p in (tmp_path / FI.BANK).glob("picks_*")) == ["picks_2026-12.json", "picks_2027-01.json"]
    assert len(out[FI.BIO]) == 2 and not (tmp_path / FI.BIO / "picks_2026-11.json").exists()
