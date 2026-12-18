import numpy as np
import pandas as pd

from compass.hist import macro_ixf as MX


def test_z_expanding_uses_no_future():
    x = pd.Series(np.arange(100, dtype=float))
    a = MX.z_expanding(x)
    y = x.copy()
    y.iloc[80:] = 1e6                                  # changing the future must not change the past
    assert np.allclose(MX.z_expanding(y).iloc[:80].dropna(), a.iloc[:80].dropna())
    assert a.iloc[:35].isna().all()


def test_asof_respects_publication_date_and_breaks():
    df = pd.DataFrame({"period": pd.to_datetime(["2020-01-01", "2020-02-01", "2021-01-01", "2021-02-01"]),
                       "value": [100.0, 101.0, 110.0, 50.0], "known_from": pd.to_datetime(["2020-02-15", "2020-03-15", "2021-02-15", "2021-03-15"]),
                       "latest": [100.0, 101.0, 110.0, 111.0]})                       # 2021-02 is a re-base in first releases
    me = pd.DatetimeIndex(["2021-02-28", "2021-03-12", "2021-03-31"])
    lvl = MX._asof(df, me)
    assert lvl.tolist() == [110.0, 110.0, 50.0]                                      # 2021-02 value unknown until 03-15
    back = MX._asof(df, me, 12)
    assert back.iloc[0] == 100.0 and np.isnan(back.iloc[2])                          # window spanning the re-base is missing


def test_rank_ic_and_cond_test():
    rng = np.random.default_rng(0)
    me = pd.date_range("2000-01-31", periods=200, freq="ME")
    z = pd.Series(rng.standard_normal(200), index=me)
    s = pd.DataFrame(rng.standard_normal((200, 40)), index=me)
    noise = pd.DataFrame(rng.standard_normal((200, 40)), index=me)
    fwd = s.mul(0.3 * z, axis=0) + noise                    # the signal works when z > 0 and reverses when z < 0
    ic = MX.rank_ic(s, fwd, s.notna())
    r = MX.cond_test(ic, z)
    assert r["b"] > 0.1 and r["nw_t"] > 5 and r["oos_r2"] > 0.2
    fwd.iloc[:, :5] = np.nan
    assert MX.rank_ic(s, fwd, s.notna()).notna().all()      # missing returns are dropped, not zero-filled


def test_eb_pool_homogeneous():
    b = pd.Series([0.01, 0.012, 0.009, 0.011, 0.010])
    se = pd.Series([0.005] * 5)
    r = MX.eb_pool(b, se)
    assert r["tau2"] == 0 and abs(r["pooled_b"] - 0.0104) < 1e-3
