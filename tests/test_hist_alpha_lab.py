import numpy as np
import pandas as pd

from compass.hist import alpha_lab as AL


def test_ols_hac_recovers_slope_and_t_shrinks_with_autocorrelated_errors():
    rng = np.random.default_rng(0)
    n = 600
    x = pd.Series(rng.normal(size=n))
    e = pd.Series(np.convolve(rng.normal(size=n + 11), np.ones(12), "valid"))      # MA(11) errors (overlap)
    y = 0.5 * x + e
    r0 = AL.ols_hac(y, x.rename("x").to_frame(), 0)
    r12 = AL.ols_hac(y, x.rename("x").to_frame(), 12)
    assert abs(r12["b"]["x"] - 0.5) < 0.6
    assert r12["n"] == n
    # an autocorrelated regressor makes HAC errors larger than iid errors
    xa = pd.Series(np.convolve(rng.normal(size=n + 11), np.ones(12), "valid"))
    ya = 0.1 * xa + e
    a0, a12 = AL.ols_hac(ya, xa.rename("x").to_frame(), 0), AL.ols_hac(ya, xa.rename("x").to_frame(), 12)
    assert abs(a12["t"]["x"]) < abs(a0["t"]["x"])


def test_expanding_transforms_use_no_future_data():
    x = pd.Series(np.arange(200, dtype=float))
    z1 = AL.z_exp(x)
    x2 = x.copy()
    x2.iloc[150:] = 1e6                                                              # change only the future
    z2 = AL.z_exp(x2)
    pd.testing.assert_series_equal(z1.iloc[:150], z2.iloc[:150])
    p1, p2 = AL.pct_exp(x), AL.pct_exp(x2)
    pd.testing.assert_series_equal(p1.iloc[:150], p2.iloc[:150])


def test_deflated_sharpe_falls_with_more_trials():
    a = AL.deflated_sharpe(0.8, 180, 2)["dsr"]
    b = AL.deflated_sharpe(0.8, 180, 200)["dsr"]
    assert 0 <= b < a <= 1


def test_pbo_high_for_pure_noise_low_for_one_true_strategy():
    rng = np.random.default_rng(1)
    noise = pd.DataFrame(rng.normal(0, 0.04, size=(240, 8)))
    assert AL.pbo_cscv(noise)["pbo"] > 0.25
    good = noise.copy()
    good[0] = good[0] + 0.03
    assert AL.pbo_cscv(good)["pbo"] < 0.1
