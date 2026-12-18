import numpy as np
import pandas as pd

from compass.hist import postv4 as V


def _frame(vals, cols):
    idx = pd.date_range("2020-01-31", periods=len(vals), freq="ME")
    return pd.DataFrame(vals, index=idx, columns=cols, dtype=float)


def test_buffer_keeps_held_names_and_list_size():
    cols = [f"n{i:02d}" for i in range(40)]
    m1 = list(range(40, 0, -1))                       # n00 best
    m2 = m1[:]
    m2[0] = 32                                        # n00 falls to 9th: outside the top 8, inside the top 40%
    m2[8] = 40
    s = _frame([m1, m2], cols)
    m = s.notna()
    plain = V.lists(s, m, "2020-01-01", q=0.2)
    buf = V.lists(s, m, "2020-01-01", q=0.2, buffer=0.2)
    assert "n00" not in plain[s.index[1]] and len(plain[s.index[1]]) == 8
    assert "n00" in buf[s.index[1]] and len(buf[s.index[1]]) == 8      # held name inside the buffer is kept


def test_clean_mcap_drops_spikes_without_filling():
    m = _frame([[100.0]] * 6 + [[10000.0]] + [[101.0]], ["x"])
    c, n = V.clean_mcap(m)
    assert n == 1 and np.isnan(c.iloc[6, 0]) and c.iloc[7, 0] == 101.0


def test_class_adjusted_mcap_splits_shared_cik():
    m = _frame([[300.0, 300.0, 50.0]], ["GOOG", "GOOGL", "X"])
    F = {"mcap": m, "mask": m.notna()}
    P = {"cmap": {"GOOG": {"cik": 1}, "GOOGL": {"cik": 1}, "X": {"cik": 2}}}
    a = V.class_adjusted_mcap(F, P).iloc[0]
    assert a["GOOG"] == 150.0 and a["GOOGL"] == 150.0 and a["X"] == 50.0


def test_multiple_testing_adjustments_are_monotone_and_bounded():
    reg = [{"test": f"t{i}", "t": 0.0, "p": p} for i, p in enumerate([0.001, 0.01, 0.04, 0.5])]
    mt = V.multiple_testing(reg)["tests"]
    assert mt["t0"]["holm"] == 0.004 and mt["t3"]["holm"] <= 1 and mt["t0"]["bh_q"] <= mt["t1"]["bh_q"] <= mt["t3"]["bh_q"]
