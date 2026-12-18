import numpy as np
import pandas as pd

from compass.hist import macro_lab as L


def test_first_release_uses_only_published_and_breaks_on_rebase():
    rows = [["2000-01-01", 100.0, "2000-02-15", 0], ["2000-02-01", 101.0, "2000-03-15", 0],
            ["2000-03-01", 50.0, "2000-04-15", 0], ["2000-04-01", 50.5, "2000-05-15", 0]]
    ends = pd.DatetimeIndex(["2000-03-31", "2000-04-30", "2000-05-31"])
    p = L.first_release_panel(rows, ends)
    assert p.loc["2000-03-31", "level"] == 101.0           # March value published 15 Apr: unknown on 31 Mar
    assert np.isnan(p.loc["2000-04-30", "g3"])               # window crosses the rebase -> missing, not bridged
    assert p.loc["2000-05-31", "level"] == 50.5


def test_stats_and_bootstrap_ci_sign():
    idx = pd.date_range("2000-01-31", periods=240, freq="ME")
    rng = np.random.default_rng(0)
    a = pd.Series(rng.normal(0.01, 0.04, 240), idx)
    s = L.stats(a)
    assert s["max_dd"] < 0 and s["sharpe"] > 0 and s["cvar_5"] < s["worst"] * 0 + a.quantile(0.05) + 1e-12
    lo, hi = L.boot_diff(a + 0.01, a, lambda x: x.mean(), n=200)
    assert lo > 0 and hi > 0
