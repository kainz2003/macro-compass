"""compass.hist.prices: offline tests (no network, no API key needed)."""
from datetime import datetime, timezone

import pytest

from compass.hist import prices as P


def _doc(name, rows, end="2022-10-28"):
    return {"meta": {"name": name, "endDate": end}, "rows": rows}


def _rows(dates, close=10.0, vol=100):
    return [[d, close + i, close + i, vol, 0.0, 1.0] for i, d in enumerate(dates)]


def test_reused_ticker_rejected_by_name():                    # GENZ -> VanEck ETF series under the old ticker
    d = _doc("VANECK DIGITAL NATIVE ECONOMY ETF", _rows(["2009-01-02", "2011-04-01"]), end="2026-12-17")
    v = P.validate(d, "Genzyme Corp", [["1995-01-01", "2011-04-04"]], today="2026-12-18")
    assert not v["ok"] and v["reasons"][0].startswith("name mismatch")


def test_truncated_history_rejected():                        # BRCM / HAR: Tiingo history starts 2016-01-04
    d = _doc("Broadcom Corp", _rows(["2016-01-04", "2016-01-29"]), end="2016-01-29")
    v = P.validate(d, "Broadcom Corp", [[None, "2016-02-01"]], today="2026-12-18")
    assert not v["ok"] and any("history starts" in r for r in v["reasons"])


def test_valid_delisted_series_with_stale_tail_flagged():     # TWTR: last row repeats the prior close, no volume
    rows = _rows(["2018-06-07", "2018-06-08", "2022-10-27"]) + [["2022-10-28", 12.0, 12.0, 0, 0.0, 1.0]]
    rows[-2][1] = 12.0
    d = _doc("Twitter Inc", rows)
    v = P.validate(d, "Twitter, Inc.", [["2018-06-07", "2022-11-01"]], today="2026-12-18")
    assert v["ok"] and v["delisted"] and v["last_traded"] == "2022-10-27"
    assert any("stale tail" in f for f in v["flags"]) and any("gaps" in f for f in v["flags"])


def test_candidates_include_bankruptcy_q_form():
    mst = {"SIVBQ": [{"exchange": "PINK", "start": "1990-03-26", "end": "2026-12-16"}]}
    assert P.candidates("SIVB", [["2018-03-19", "2023-03-15"]], mst) == ["SIVBQ"]
    assert P.candidates("CEPH", [[None, "2011-10-17"]], mst) == []


def test_prod_window_guard():
    assert P.in_prod_window(datetime(2026, 12, 17, 21, 50, tzinfo=timezone.utc))     # Thu main run
    assert P.in_prod_window(datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc))      # Fri morning recovery
    assert not P.in_prod_window(datetime(2026, 12, 18, 16, 0, tzinfo=timezone.utc))


def test_run_pauses_without_writing_partial(tmp_path, monkeypatch):
    monkeypatch.setenv("HIST_DIR", str(tmp_path))
    monkeypatch.setattr(P, "master", lambda: {"OLD": [{"exchange": "NYSE", "start": "2000-01-03", "end": "2015-06-01"}]})
    m = {"intervals": {"OLD": [[None, "2015-06-01"]]}, "names": {"OLD": "Old Co"}}

    class C:
        def get(self, *a):
            raise P.Paused("budget")
    v = P.run(m, ["OLD"], client=C())
    assert "OLD" not in v and v["_paused"]["reason"] == "budget"
    assert not (tmp_path / "prices" / "OLD.json.gz").exists()
