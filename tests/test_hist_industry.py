import numpy as np
import pandas as pd

from compass.hist import banks as BK
from compass.hist import industry as IN


def test_pit_quarterly_respects_filing_lag():
    lp = pd.DataFrame({"label": ["A", "A"], "q": pd.to_datetime(["2020-03-31", "2020-06-30"]), "x": [1.0, 2.0]})
    me = pd.date_range("2020-04-30", "2020-10-31", freq="ME")
    w = IN.pit_quarterly(lp, "x", me, lag_days=60)
    assert np.isnan(w.loc["2020-04-30", "A"])            # Q1 + 60d = 2020-05-30
    assert w.loc["2020-05-31", "A"] == 1.0
    assert w.loc["2020-07-31", "A"] == 1.0               # Q2 + 60d = 2020-08-29
    assert w.loc["2020-08-31", "A"] == 2.0


def test_cohort_returns_rank_and_exit_not_zero():
    me = pd.date_range("2015-01-31", periods=30, freq="ME")
    names = [f"N{i}" for i in range(9)]
    r = pd.DataFrame({n: [0.01 * (i - 4)] * 30 for i, n in enumerate(names)}, index=me)
    score = pd.DataFrame({n: [float(i)] * 30 for i, n in enumerate(names)}, index=me)
    mask = pd.DataFrame(True, index=me, columns=names)
    r.loc[me[10]:, "N8"] = np.nan                          # best name exits; its later months must not count as 0
    c = IN.cohort_returns(score, mask, r, h=1, q=1 / 3)
    out = c["r"]
    assert out.loc[me[5], "buy"] > out.loc[me[5], "sell"]
    assert abs(out.loc[me[12], "buy"] - 0.025) < 1e-9     # survivors N7, N6 only
    df = IN.ls_series(c, cost_bp=0, borrow_bp_yr=0)
    assert (df["ls_gross"].dropna() > 0).all()


def test_prep_decumulates_ytd_only_when_contiguous():
    raw = pd.DataFrame({"CERT": [1, 1, 1], "REPDTE": ["20200331", "20200630", "20201231"], "RSSDHCR": ["9", "9", "9"],
                        "NAMEHCR": ["H"] * 3, "NAMEFULL": ["B"] * 3})
    for c in BK.FIELDS[5:]:
        raw[c] = 1.0
    raw["NETINC"] = [10.0, 25.0, 60.0]
    d = BK._prep(raw).set_index("q")
    assert d.loc["2020-03-31", "NETINC_Q"] == 10.0
    assert d.loc["2020-06-30", "NETINC_Q"] == 15.0
    assert np.isnan(d.loc["2020-12-31", "NETINC_Q"])       # Q3 missing: no fabricated Q4 flow


def test_signals_four_quarter_change_needs_exact_lag():
    q = pd.to_datetime(["2019-03-31", "2019-06-30", "2020-03-31", "2020-09-30"])
    lp = pd.DataFrame({"label": "A", "type": "commercial", "q": q})
    for c in BK.FIELDS[5:] + BK.FLOW:
        lp[c] = 100.0
    lp["LNLSGR"] = [100.0, 100.0, 150.0, 200.0]
    s = BK.signals(lp).set_index("q")
    assert abs(s.loc["2020-03-31", "c_loangr"] - 0.5) < 1e-12
    assert np.isnan(s.loc["2020-09-30", "c_loangr"])       # 2019-09-30 not on file
