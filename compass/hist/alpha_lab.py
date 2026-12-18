"""Alpha programme research helpers (research only; nothing here feeds v4, forward tests or production).

Statistics written from scratch (numpy) so reproductions do not reuse the code that produced the original
results: OLS with Newey-West (HAC) standard errors, expanding-window transforms, walk-forward evaluation,
deflated Sharpe ratio and probability of backtest overfitting (CSCV).
"""
from __future__ import annotations

import itertools
import math

import numpy as np
import pandas as pd


# ---------------------------------------------------------------- regression with HAC errors
def ols_hac(y: pd.Series, X: pd.DataFrame, lag: int) -> dict:
    d = pd.concat([y.rename("_y"), X], axis=1).dropna()
    if len(d) < 30:
        return {"n": len(d)}
    Y = d["_y"].values
    Z = np.column_stack([np.ones(len(d)), d.drop(columns="_y").values])
    XtX_inv = np.linalg.inv(Z.T @ Z)
    b = XtX_inv @ Z.T @ Y
    e = Y - Z @ b
    g = Z * e[:, None]
    S = g.T @ g
    for k in range(1, lag + 1):
        w = 1 - k / (lag + 1)
        G = g[k:].T @ g[:-k]
        S += w * (G + G.T)
    V = XtX_inv @ S @ XtX_inv
    se = np.sqrt(np.diag(V))
    names = ["const"] + list(X.columns)
    r2 = 1 - (e ** 2).sum() / ((Y - Y.mean()) ** 2).sum()
    return {"n": len(d), "b": dict(zip(names, b.round(6))), "t": dict(zip(names, (b / se).round(3))), "r2": float(r2)}


def fwd_sum(r: pd.Series, h: int) -> pd.Series:
    """sum of returns over t+1..t+h aligned at t (NaN if any month is missing)"""
    return sum(r.shift(-k) for k in range(1, h + 1))


def z_exp(x: pd.Series, min_n: int = 60) -> pd.Series:
    return (x - x.expanding(min_n).mean()) / x.expanding(min_n).std()


def pct_exp(x: pd.Series, min_n: int = 60) -> pd.Series:
    return x.expanding(min_n).rank(pct=True)


def pct_roll(x: pd.Series, n: int = 120) -> pd.Series:
    return x.rolling(n, min_periods=n).rank(pct=True)


def terc_exp(x: pd.Series, min_n: int = 60) -> pd.Series:
    p = pct_exp(x, min_n)
    return pd.Series(np.select([p <= 1 / 3, p <= 2 / 3, p > 2 / 3], ["low", "mid", "high"], None), index=x.index).where(p.notna())


def walk_forward_r2(y: pd.Series, x: pd.DataFrame, min_train: int = 120) -> dict:
    d = pd.concat([y.rename("_y"), x], axis=1).dropna()
    fc, base, yo = [], [], []
    for i in range(min_train, len(d)):
        tr = d.iloc[:i]
        Z = np.column_stack([np.ones(i), tr.drop(columns="_y").values])
        b = np.linalg.lstsq(Z, tr["_y"].values, rcond=None)[0]
        fc.append(b[0] + d.drop(columns="_y").iloc[i].values @ b[1:])
        base.append(tr["_y"].mean())
        yo.append(d["_y"].iloc[i])
    fc, base, yo = map(np.array, (fc, base, yo))
    if not len(yo):
        return {}
    return {"oos_months": len(yo), "oos_r2": float(1 - ((yo - fc) ** 2).sum() / ((yo - base) ** 2).sum()),
            "hit_rate_sign": float(np.mean(np.sign(fc - base) == np.sign(yo - base)))}


# ---------------------------------------------------------------- performance
def perf(r: pd.Series) -> dict:
    r = r.dropna()
    if len(r) < 12:
        return {"months": len(r)}
    nav = (1 + r).cumprod()
    dd = float((nav / nav.cummax() - 1).min())
    ann = float((nav.iloc[-1]) ** (12 / len(r)) - 1)
    vol = float(r.std() * math.sqrt(12))
    down = float(np.sqrt((np.minimum(r, 0) ** 2).mean()) * math.sqrt(12))
    return {"months": len(r), "cagr": ann, "vol": vol, "sharpe": float(r.mean() / r.std() * math.sqrt(12)) if r.std() > 0 else None,
            "sortino": float(r.mean() * 12 / down) if down > 0 else None, "max_dd": dd, "calmar": ann / abs(dd) if dd < 0 else None,
            "hit_rate": float((r > 0).mean()), "worst_month": float(r.min()), "es95_month": float(r[r <= r.quantile(0.05)].mean())}


def deflated_sharpe(sr_ann: float, n_months: int, n_trials: int, skew: float = 0.0, kurt: float = 3.0, var_trials_sr: float | None = None) -> dict:
    """Bailey & Lopez de Prado (2014). sr in annual units; converted to monthly. var_trials_sr: variance of the
    trial Sharpe ratios (monthly units); default uses the expected maximum of n iid N(0, 1/n_months) Sharpes."""
    from scipy.stats import norm
    sr = sr_ann / math.sqrt(12)
    v = var_trials_sr if var_trials_sr is not None else 1.0 / n_months
    emc = 0.5772156649
    sr0 = math.sqrt(v) * ((1 - emc) * norm.ppf(1 - 1 / n_trials) + emc * norm.ppf(1 - 1 / (n_trials * math.e))) if n_trials > 1 else 0.0
    den = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr ** 2))
    z = (sr - sr0) * math.sqrt(n_months - 1) / den
    return {"sr0_ann": sr0 * math.sqrt(12), "dsr": float(norm.cdf(z)), "trials": n_trials}


def pbo_cscv(M: pd.DataFrame, s: int = 10) -> dict:
    """Probability of backtest overfitting (Bailey et al. 2017): M = months x strategies (returns). Split into s
    blocks; for every half/half combination pick the best in-sample Sharpe and record its out-of-sample rank."""
    M = M.dropna()
    T = len(M) // s * s
    blocks = np.array_split(np.arange(T), s)
    lam = []
    for comb in itertools.combinations(range(s), s // 2):
        tr = np.concatenate([blocks[i] for i in comb])
        te = np.concatenate([blocks[i] for i in range(s) if i not in comb])
        sr_tr = M.iloc[tr].mean() / M.iloc[tr].std()
        sr_te = M.iloc[te].mean() / M.iloc[te].std()
        best = sr_tr.idxmax()
        w = (sr_te.rank()[best]) / (len(sr_te) + 1)
        lam.append(math.log(w / (1 - w)))
    lam = np.array(lam)
    return {"pbo": float((lam <= 0).mean()), "combinations": len(lam), "strategies": M.shape[1]}
