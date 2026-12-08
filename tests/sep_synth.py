"""Synthetic French-like panel for the separation engine: 48 industries with the real F49 sector map, a macro
cycle (first-release-like YoY series) and optional planted effects."""
import numpy as np
import pandas as pd

from compass import research_data as rd


def make(T=1100, mom_edge=0.0, macro_edge=0.0, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.period_range("1926-07", periods=T, freq="M")
    t = np.arange(T)
    g = 3 + 2.5 * np.sin(2 * np.pi * t / 70) + np.cumsum(rng.normal(0, 0.15, T)) * 0.1 + rng.normal(0, 0.4, T)
    infl = 3 + 2 * np.sin(2 * np.pi * t / 110 + 1) + rng.normal(0, 0.3, T)
    infl[: 552] = np.nan                                   # CPI first releases start in 1972
    ms = rd.macro_state(pd.Series(g, idx), pd.Series(infl, idx))
    contr = (ms.phase == "Contraction").shift(1).fillna(False).values.astype(bool)
    rf = np.full(T, 0.003)
    vol = np.where(contr, 0.06, 0.04) if macro_edge else np.full(T, 0.045)
    mkt = 0.006 - macro_edge * contr + vol * rng.normal(size=T)
    cols = list(rd.F49_SECTOR)
    N = len(cols)
    a = rng.normal(0, 1, N)
    R = np.zeros((T, N))
    for i in range(T):
        a = 0.97 * a + rng.normal(0, 0.25, N)
        R[i] = rf[i] + rng.uniform(0.7, 1.3, N) * (mkt[i] - rf[i]) + mom_edge * a + rng.normal(0, 0.035, N)
    rets = pd.DataFrame(R, index=idx, columns=cols)
    factors = pd.DataFrame({"Mkt-RF": mkt - rf, "RF": rf}, index=idx)
    return rets, factors, ms
