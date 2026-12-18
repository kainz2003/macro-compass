"""compass.hist.panel / study: offline tests on synthetic data."""
import numpy as np
import pandas as pd

from compass.hist import panel as P, study as S


def _adj():
    idx = pd.bdate_range("2020-01-01", "2020-06-30")
    a = pd.DataFrame({"LIVE": np.linspace(100, 125, len(idx)), "GONE": np.linspace(50, 60, len(idx))}, idx)
    a.loc[a.index > "2020-03-13", "GONE"] = np.nan          # cash merger: last trade 2020-03-13
    return a


def test_monthly_returns_terminal_then_nan():
    a = _adj()
    me = P.month_ends(a)
    r = P.monthly_returns(a, me)
    assert pd.notna(r.loc["2020-03-31", "GONE"])              # return to the last close inside March
    assert r.loc["2020-04-30":, "GONE"].isna().all()          # never carried past the delisting month


def test_universe_and_forward_returns_after_delisting():
    a = _adj()
    me = P.month_ends(a)
    delist = P.delist_info(a, {}, me[-1])
    assert list(delist) == ["GONE"]
    mem = pd.DataFrame(True, index=me, columns=["LIVE", "GONE"])
    u = S.universe(mem, a, delist)
    assert u.loc["2020-02-28", "GONE"] and not u.loc["2020-03-31", "GONE"]
    f3 = S.forward_returns(P.monthly_returns(a, me), delist, 3)
    r = P.monthly_returns(a, me)
    assert abs(f3.loc["2020-02-28", "GONE"] - r.loc["2020-03-31", "GONE"]) < 1e-12   # then cash (0) for Apr, May


def test_multiple_testing_and_nw():
    p = {"a": 0.001, "b": 0.02, "c": 0.04, "d": 0.5}
    h, q = S.holm(p), S.bh(p)
    assert abs(h["a"] - 0.004) < 1e-12 and abs(h["b"] - 0.06) < 1e-12 and h["d"] == 0.5
    assert abs(q["c"] - 0.04 * 4 / 3) < 1e-12 and q["a"] <= q["b"] <= q["c"] <= q["d"]
    x = pd.Series(np.r_[np.ones(30) * 0.02, np.ones(30) * 0.0])
    assert S.nw_t(x, 1) > 0 and S.nw_t(x[:10], 1) is None
    assert S.p_two_sided(1.959964) - 0.05 < 1e-4


def test_zscore_respects_mask():
    me = pd.date_range("2020-01-31", periods=2, freq="ME")
    x = pd.DataFrame(np.arange(10.0).reshape(2, 5), me, list("ABCDE"))
    mask = pd.DataFrame(True, me, list("ABCDE")); mask.loc[:, "E"] = False
    z = S.zscore(x, mask)
    assert z["E"].isna().all() and abs(z.loc[me[0], ["A", "B", "C", "D"]].mean()) < 1e-12
