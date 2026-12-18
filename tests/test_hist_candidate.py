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


def test_long_table_maps_cells_and_v4_hides_momentum_in_bear_states():
    idx = pd.date_range("2020-01-31", periods=2, freq="ME")
    cols = ["a", "b", "c"]
    mask = pd.DataFrame([[True, False, True], [True, True, False]], index=idx, columns=cols)
    X = {"f": pd.DataFrame([[1, 2, 3], [4, 5, 6]], index=idx, columns=cols, dtype=float)}
    D = C._long(X, mask, ["f"], X["f"] * 10)
    assert list(D["f"]) == [1, 3, 4, 5] and list(D["y"]) == [10, 30, 40, 50] and list(D["col"]) == [0, 2, 0, 1]
    R = {k: pd.DataFrame(0.1, index=idx, columns=cols) for k in C.RULES}
    for k in ("mom_6_1", "hi52"):
        R[k] = pd.DataFrame(0.2, index=idx, columns=cols)
    F = {"R": R, "mask": mask, "mcap": pd.DataFrame([[1, 2, 3], [3, 2, 1]], index=idx, columns=cols, dtype=float),
         "bear": pd.Series([False, True], index=idx)}
    X4 = C.v4_inputs(F)
    assert X4["mom_12_1"].iloc[1].isna().all() and X4["mom_12_1"].iloc[0].notna().all()
    assert X4["d_accruals"].iloc[1].notna().all() and "size" in X4


def test_blend_rows_must_align():
    idx = pd.DatetimeIndex(["2026-11-30"])
    r = pd.DataFrame([[0.1, 0.2, 0.3]], index=idx, columns=["a", "b", "c"])
    m = pd.DataFrame([[3.0, 2.0, 1.0]], index=idx, columns=["a", "b", "c"])
    s = C.blend(r, m).iloc[0]
    assert s["a"] == s["c"] and s["b"] == 2 / 3          # equal mix of the two percentiles, not rules only
