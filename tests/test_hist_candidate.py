import numpy as np
import pandas as pd

from compass.hist import candidate as C


def test_rules_score_drops_momentum_in_bear_state_and_needs_four_inputs():
    idx = pd.date_range("2020-01-31", periods=2, freq="ME")
    cols = ["a", "b"]
    R = {k: pd.DataFrame(0.1, index=idx, columns=cols) for k in C.RULES}
    R["mom_12_1"] = pd.DataFrame(0.5, index=idx, columns=cols)
    F = {"R": R, "bear": pd.Series([False, True], index=idx)}
    s = C.rules_score(F)
    assert abs(s.iloc[0, 0] - (0.1 * 8 + 0.5) / 9) < 1e-12 and abs(s.iloc[1, 0] - 0.1) < 1e-12
    few = C.rules_score(F, ["d_accruals", "gpa", "issuance"])
    assert few.notna().all().all()                       # fewer than 4 components: require all of them
    R["gpa"].iloc[0, 0] = np.nan
    assert np.isnan(C.rules_score(F, ["d_accruals", "gpa", "issuance"]).iloc[0, 0])


def test_perf_against_benchmark():
    idx = pd.date_range("2015-01-31", periods=60, freq="ME")
    rng = np.random.default_rng(2)
    b = pd.Series(rng.normal(0.008, 0.04, 60), idx)
    r = b + 0.002
    p = C.perf(r, pd.Series(0.0, idx), b)
    assert abs(p["excess_vs_sp500_ann"] - 0.024) < 1e-9 and abs(p["beta"] - 1) < 1e-9 and p["months_beating_sp500"] == 1.0
