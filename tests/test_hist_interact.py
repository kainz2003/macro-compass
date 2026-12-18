import numpy as np
import pandas as pd

from compass.hist import interact as I


def test_ff12_mapping():
    assert I.ff12(1311) == "Enrgy" and I.ff12(6022) == "Money" and I.ff12(7372) == "BusEq"
    assert I.ff12(1040) == "Other" and I.ff12(None) is None and I.ff12("2834") == "Hlth"


def test_industry_rank_and_relative_label():
    idx = pd.date_range("2020-01-31", periods=2, freq="ME")
    cols = [f"s{i}" for i in range(12)]
    ind = pd.Series(["A"] * 6 + ["B"] * 6, index=cols)
    x = pd.DataFrame([list(range(12))] * 2, index=idx, columns=cols, dtype=float)
    mask = pd.DataFrame(True, index=idx, columns=cols)
    r = I.ind_rank(x, ind, mask)
    assert np.allclose(r.iloc[0, :6].values, r.iloc[0, 6:].values)      # ranked within industry, not across
    assert abs(r.iloc[0].mean()) < 1e-12 and r.iloc[0].max() < 0.5
    mask.iloc[0, 1] = False                                               # A drops to 5 names -> missing
    assert r.iloc[0, :6].notna().all() and I.ind_rank(x, ind, mask).iloc[0, :6].isna().all()
    y = I.ind_relative(x, ind)
    assert np.allclose(y.iloc[0, :6].mean(), 0) and np.allclose(y.iloc[0, :6].values, y.iloc[0, 6:].values)


def test_fm_interaction_recovers_product():
    rng = np.random.default_rng(0)
    idx = pd.date_range("2015-01-31", periods=30, freq="ME")
    cols = [f"s{i}" for i in range(300)]
    a = pd.DataFrame(rng.uniform(-.5, .5, (30, 300)), idx, cols)
    b = pd.DataFrame(rng.uniform(-.5, .5, (30, 300)), idx, cols)
    y = a * b + 0.01 * rng.normal(size=(30, 300))
    c = I.fm_interaction(a, b, y, "2015-01-01")
    assert c["ab"].mean() > 1 and abs(c["a"].mean()) < 0.1
