"""Research-only industry long/short evaluator (industry-neutral: every comparison is within one industry universe).

Portfolios are overlapping Jegadeesh-Titman cohorts: each month t a cohort is formed from scores known at t (top / bottom
fraction of the industry universe), equal-weighted (or inverse-volatility) at formation and held buy-and-hold for h months
(no monthly rebalancing inside a cohort, which would repeatedly buy collapsed names); the strategy holds the average of the h live cohorts. A held name with no return in a month (exit) is dropped from
that month's cohort average, i.e. its terminal value is reinvested in the cohort's survivors; missing returns are never
treated as zero. The industry benchmark is the same construction over the whole industry universe.

Costs: one-way traded notional x cost_bp per leg (drift ignored), plus an assumed borrow fee on the short leg, labelled
theoretical (no historical borrow-fee data).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import interact as I


def pit_quarterly(lp: pd.DataFrame, col: str, me: pd.DatetimeIndex, lag_days: int = 60, max_age_days: int = 280) -> pd.DataFrame:
    """(label, q, value) -> month-end x label: latest quarter q with q + lag_days <= month end, at most max_age_days old"""
    w = lp.pivot_table(index="q", columns="label", values=col, aggfunc="last").sort_index()
    avail = w.index + pd.Timedelta(days=lag_days)
    k = avail.searchsorted(me, side="right") - 1
    filled = w.ffill()
    qdate = pd.DataFrame(np.where(w.notna(), w.index.values[:, None], np.datetime64("NaT")), index=w.index, columns=w.columns).ffill()
    ok = k >= 0
    vals = np.full((len(me), w.shape[1]), np.nan)
    vals[ok] = filled.values[k[ok]]
    qd = np.full((len(me), w.shape[1]), np.datetime64("NaT"), dtype="datetime64[ns]")
    qd[ok] = qdate.values[k[ok]]
    age = (me.values[:, None] - qd) / np.timedelta64(1, "D")
    vals[~(age <= max_age_days)] = np.nan
    return pd.DataFrame(vals, index=me, columns=w.columns)


def trailing_vol(rets: pd.DataFrame, n: int = 12) -> pd.DataFrame:
    return rets.rolling(n, min_periods=8).std()


def _cohort_weights(score_row: pd.Series, side: str, q: float, how: str, vol_row: pd.Series | None) -> pd.Series:
    s = score_row.dropna()
    k = max(int(round(len(s) * q)), 1)
    pick = s.nlargest(k).index if side == "buy" else (s.nsmallest(k).index if side == "sell" else s.index)
    if how == "inv_vol" and vol_row is not None:
        v = vol_row.reindex(pick)
        v = v.fillna(v.median())
        w = (1 / v).clip(upper=(1 / v).median() * 3)
    else:
        w = pd.Series(1.0, index=pick)
    return w / w.sum()


def cohort_returns(score: pd.DataFrame, mask: pd.DataFrame, rets: pd.DataFrame, h: int, q: float = 1 / 3, how: str = "equal",
                   start: str | None = None, min_n: int = 6, vol: pd.DataFrame | None = None) -> dict:
    """monthly series for 'buy', 'sell', 'bench' (all names) plus one-way traded notional per leg"""
    me = score.index
    cols = score.columns
    sc = score.where(mask)
    if start:
        sc.loc[sc.index < pd.Timestamp(start)] = np.nan
    R = rets.reindex(index=me, columns=cols).values
    V = vol.reindex(index=me, columns=cols) if vol is not None else None
    T, N = sc.shape
    W = {s: np.zeros((T, N)) for s in ("buy", "sell", "bench")}
    formed = np.zeros(T, bool)
    for t in range(T):
        row = sc.iloc[t]
        if row.notna().sum() < min_n:
            continue
        formed[t] = True
        vr = V.iloc[t] if V is not None else None
        for s in W:
            w = _cohort_weights(row, s, q, how, vr)
            W[s][t, cols.get_indexer(w.index)] = w.values
    if not formed.any():
        return {}
    ok = ~np.isnan(R)
    Rz = np.where(ok, R, 0.0)
    CL = np.cumsum(np.log1p(np.clip(Rz, -0.9999, None)), axis=0)   # cumulative log growth (no return -> no growth)
    out, turn = {}, {}
    for s, Ws in W.items():
        num = np.full((T, h), np.nan)
        agg = np.zeros((T, N))
        nlive = np.zeros(T)
        for j in range(1, h + 1):
            src = np.full(T, -1)
            src[j:] = np.arange(T - j)
            valid = (src >= 0) & formed[np.clip(src, 0, None)]
            s0 = np.clip(src, 0, None)
            prev = np.clip(np.arange(T) - 1, 0, None)
            drift = np.exp(np.clip(CL[prev] - CL[s0], -50, 50))     # buy-and-hold drift since formation
            Wj = np.where(valid[:, None], Ws[s0] * drift, 0.0)
            den = (Wj * ok).sum(1)
            num[:, j - 1] = np.where(den > 0, (Wj * Rz).sum(1) / np.where(den > 0, den, 1), np.nan)
            agg += Wj
            nlive += valid
        agg = agg / np.where(nlive > 0, nlive, 1)[:, None]
        r = np.nanmean(np.where(np.isnan(num), np.nan, num), axis=1) if h else None
        has = ~np.all(np.isnan(num), axis=1)
        tw = np.r_[0.5, np.abs(np.diff(agg, axis=0)).sum(1) / 2]
        idx = me[has]
        out[s] = pd.Series(r[has], index=idx)
        turn[s] = pd.Series(tw[has], index=idx)
    return {"r": pd.DataFrame(out), "turnover": pd.DataFrame(turn)}


def ls_series(c: dict, cost_bp: float = 10.0, borrow_bp_yr: float = 30.0) -> pd.DataFrame:
    r, t = c["r"], c["turnover"]
    cost_b = t["buy"] * 2 * cost_bp / 1e4                     # one-way traded x 2 (sell old + buy new) x cost per side
    cost_s = t["sell"] * 2 * cost_bp / 1e4
    df = pd.DataFrame({"buy": r["buy"], "sell": r["sell"], "bench": r["bench"]})
    df["buy_ex"] = df["buy"] - df["bench"]
    df["sell_ex"] = df["sell"] - df["bench"]
    df["ls_gross"] = df["buy"] - df["sell"]
    df["ls_net"] = df["ls_gross"] - cost_b - cost_s - borrow_bp_yr / 1e4 / 12
    df["buy_ex_net"] = df["buy_ex"] - cost_b
    return df


def stats(x: pd.Series, h: int = 1) -> dict:
    x = x.dropna()
    if len(x) < 24:
        return {"months": len(x)}
    nav = (1 + x).cumprod()
    dd = float((nav / nav.cummax() - 1).min())
    dn = x[x < 0]
    ddev = float(math.sqrt((np.minimum(x, 0) ** 2).mean()) * math.sqrt(12))
    yrs = x.groupby(x.index.year).apply(lambda g: (1 + g).prod() - 1)
    half = len(x) // 2
    return {"months": len(x), "ann_mean": float(x.mean() * 12), "ann_vol": float(x.std() * math.sqrt(12)),
            "sharpe": float(x.mean() / x.std() * math.sqrt(12)) if x.std() > 0 else None,
            "sortino": float(x.mean() * 12 / ddev) if ddev > 0 else None, "downside_dev": ddev, "max_dd": dd,
            "nw_t": I.summ(x, max(h, 1))["nw_t"],
            "pct_years_pos": float((yrs > 0).mean()), "first_half_ann": float(x.iloc[:half].mean() * 12),
            "second_half_ann": float(x.iloc[half:].mean() * 12), "worst_month": float(x.min()), "n_neg": int(len(dn))}


def beta_alpha(ls: pd.Series, mkt: pd.Series, ind: pd.Series) -> dict:
    df = pd.concat({"y": ls, "m": mkt, "i": ind}, axis=1).dropna()
    if len(df) < 36:
        return {}
    X = np.column_stack([np.ones(len(df)), df["m"], df["i"] - df["m"]])
    b, *_ = np.linalg.lstsq(X, df["y"].values, rcond=None)
    res = df["y"].values - X @ b
    return {"alpha_ann": float(b[0] * 12), "beta_mkt": float(b[1]), "beta_ind_minus_mkt": float(b[2]),
            "alpha_t_approx": float(b[0] / (res.std() / math.sqrt(len(df))))}


def ic(score: pd.DataFrame, mask: pd.DataFrame, fwd: pd.DataFrame, start: str | None = None, min_n: int = 6) -> dict:
    out = {}
    for t in score.index:
        if start and t < pd.Timestamp(start):
            continue
        s, y = score.loc[t].where(mask.loc[t]), fwd.loc[t] if t in fwd.index else None
        if y is None:
            continue
        ok = s.notna() & y.notna()
        if ok.sum() >= min_n:
            out[t] = s[ok].rank().corr(y[ok].rank())
    x = pd.Series(out)
    return {"ic_mean": float(x.mean()) if len(x) else None, "ic_months": len(x)}


def forward(rets: pd.DataFrame, h: int) -> pd.DataFrame:
    """h-month compounded forward return from t+1 over the months with a return (an exit's proceeds are held as cash
    for the rest of the window; a name with no return at all stays NaN)"""
    lr = np.log1p(rets)
    cnt = sum(lr.shift(-k).notna().astype(int) for k in range(1, h + 1))
    part = sum(lr.shift(-k).fillna(0) for k in range(1, h + 1))
    return np.expm1(part.where(cnt > 0))


def evaluate(name: str, score: pd.DataFrame, mask: pd.DataFrame, rets: pd.DataFrame, mkt: pd.Series, start: str,
             horizons=(3, 6, 12, 24), q: float = 1 / 3, vol: pd.DataFrame | None = None, cost_bp: float = 10.0,
             borrow_bp_yr: float = 30.0, primary_h: int = 6) -> dict:
    res = {"name": name, "h": {}}
    for h in horizons:
        for how in ("equal", "inv_vol"):
            if how == "inv_vol" and h != primary_h:
                continue
            c = cohort_returns(score, mask, rets, h, q, how, start, vol=vol)
            if not c:
                continue
            df = ls_series(c, cost_bp, borrow_bp_yr)
            key = f"{h}m" + ("" if how == "equal" else "_invvol")
            res["h"][key] = {"buy_ex": stats(df["buy_ex"], h), "sell_ex": stats(df["sell_ex"], h), "ls_gross": stats(df["ls_gross"], h),
                             "ls_net": stats(df["ls_net"], h), "turnover_oneway_m": float(c["turnover"][["buy", "sell"]].mean().mean()),
                             "beta": beta_alpha(df["ls_net"], mkt, df["bench"])}
            if h == primary_h and how == "equal":
                res["yearly_ls_net"] = {str(y): round(float((1 + g).prod() - 1), 4) for y, g in df["ls_net"].groupby(df.index.year)}
                res["yearly_buy_ex"] = {str(y): round(float((1 + g).prod() - 1), 4) for y, g in df["buy_ex"].groupby(df.index.year)}
                res["_series"] = df
    fwd = forward(rets, primary_h)
    res["ic"] = ic(score, mask, fwd, start)
    return res
