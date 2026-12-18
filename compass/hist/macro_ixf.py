"""Macro regime x industry x factor interactions (research only; stage-1 screen).

Question: is a company-level signal's predictive power conditional on the PIT macro environment (and on the industry)?
Not a model; nothing here feeds v4, the forward tests or production.

Method (same for every pre-specified hypothesis):
  1. per month t, the signal's rank IC inside its universe vs next-month return (Spearman; missing returns stay missing);
  2. time-series regression IC_{t} = a + b * z_t, z_t a PIT macro state known at t (standardised on an expanding window,
     36 months minimum, so no future mean/sd); NW t on b (lag 3);
  3. walk-forward: from 60 months on, predict IC_{t} with the expanding-window fit; OOS R^2 vs the expanding mean, and
     the IC of a "timed" signal (sign of the forecast) vs the static signal;
  4. levels (z of the level) and transitions (z of the 6-month change) are separate tests;
  5. Holm and BH over the whole family.
Industry-level hypotheses use French 49 industry returns relative to the market (time series, 1975+).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import store

EXTRA = {"indpro": "INDPRO", "sloos_ci_tight": "DRTSCILM", "ci_loans": "BUSLOANS", "m2": "M2SL", "sentiment": "UMCSENT", "new_orders": "NEWORDER"}


# ---------------------------------------------------------------- PIT macro states at month ends
def _extra(sid: str) -> pd.DataFrame:
    """first releases with their publication date (ALFRED), cached in HIST_DIR/macro/<sid>.first.json.gz"""
    from .. import pit
    from . import macro as MC
    p = store.path("macro", f"{sid}.first.json.gz")
    rows = store.read(p) if store.fresh(p, 25) else None
    if rows is None:
        rows = pit.load_alfred(sid, MC._key(), start="1990-01-01")
        store.write(p, rows)
    df = pd.DataFrame(rows, columns=["period", "value", "known_from", "latest"])
    df["period"], df["known_from"] = pd.to_datetime(df["period"]), pd.to_datetime(df["known_from"])
    return df


def _asof(df: pd.DataFrame, me: pd.DatetimeIndex, months_back: int = 0) -> pd.Series:
    """value of the latest period known at t (known_from <= t); with months_back, the first-release value of the period
    `months_back` months before that latest period (first releases only, never later revisions)"""
    d = df.sort_values("period").reset_index(drop=True)
    brk = pd.Series(False, index=d.index)
    if months_back and "latest" in d and d["latest"].notna().any():   # base change between first releases (re-indexing)
        lf, ll = np.log(d["value"].where(d["value"] > 0)), np.log(d["latest"].astype(float).where(d["latest"] > 0))
        brk = ((lf.diff() - ll.diff()).abs() > 0.03).fillna(False)
    out = {}
    for t in me:
        k = d[d["known_from"] <= t]
        if not len(k):
            continue
        if months_back:
            p = k["period"].iloc[-1] - pd.DateOffset(months=months_back)
            x = k[k["period"] <= p]
            span = brk[(d["period"] > p) & (d["period"] <= k["period"].iloc[-1])]
            out[t] = x["value"].iloc[-1] if len(x) and (p - x["period"].iloc[-1]).days < 100 and not span.any() else np.nan
        else:
            out[t] = k["value"].iloc[-1]
    return pd.Series(out, dtype=float).reindex(me)


def states(me: pd.DatetimeIndex) -> pd.DataFrame:
    """raw PIT macro variables at month ends (1995+ where available)"""
    from . import macro as MC
    m = MC.load()
    X = pd.DataFrame(index=me)
    for k in ("dgs10", "dgs2", "dff", "baa10y", "vix", "t10yie"):
        X[k] = _asof(m[k], me)
    X["curve"] = X["dgs10"] - X["dgs2"]
    X["real10"] = X["dgs10"] - X["t10yie"]
    for k in ("cpi", "payems", "unrate", "nfci"):
        df = m[k]
        X[k] = _asof(df, me)
        if k in ("cpi", "payems"):
            X[k + "_g12"] = np.log(X[k] / _asof(df, me, 12))
    X["unrate_chg12"] = X["unrate"] - _asof(m["unrate"], me, 12)
    for k, sid in EXTRA.items():
        try:
            df = _extra(sid)
        except Exception as e:                                  # record, never fill
            X[k] = np.nan
            X.attrs.setdefault("missing", {})[k] = str(e)[:120]
            continue
        X[k] = _asof(df, me)
        if k in ("indpro", "ci_loans", "m2", "new_orders"):
            X[k + "_g12"] = np.log(X[k] / _asof(df, me, 12))
    return X


def z_expanding(x: pd.Series, min_n: int = 36) -> pd.Series:
    mu, sd = x.expanding(min_n).mean(), x.expanding(min_n).std()
    return (x - mu) / sd


def level_and_change(x: pd.Series, k: int = 6) -> dict[str, pd.Series]:
    return {"level": z_expanding(x), "change": z_expanding(x - x.shift(k))}


# ---------------------------------------------------------------- statistics
def rank_ic(score: pd.DataFrame, fwd: pd.DataFrame, mask: pd.DataFrame, min_n: int = 8) -> pd.Series:
    a = score.where(mask)
    b = fwd.reindex_like(a).where(a.notna())
    a = a.where(b.notna())
    n = a.notna().sum(axis=1)
    ra, rb = a.rank(axis=1), b.rank(axis=1)
    ra, rb = ra.sub(ra.mean(axis=1), axis=0), rb.sub(rb.mean(axis=1), axis=0)
    ic = (ra * rb).sum(axis=1) / np.sqrt((ra ** 2).sum(axis=1) * (rb ** 2).sum(axis=1))
    return ic.where(n >= min_n)


def cond_test(y: pd.Series, z: pd.Series, lag: int = 3, min_train: int = 60) -> dict:
    """y_t (IC or relative return in month t+1 formed at t) on z_t; in-sample b with NW t; walk-forward OOS"""
    from . import interact as I
    d = pd.concat([y.rename("y"), z.rename("z")], axis=1).dropna()
    if len(d) < min_train + 24:
        return {"months": len(d)}
    Z = np.column_stack([np.ones(len(d)), d["z"].values])
    b = np.linalg.lstsq(Z, d["y"].values, rcond=None)[0]
    e = d["y"].values - Z @ b
    # NW t for the slope via the moment series (z - zbar) * e / var(z)
    zc = d["z"] - d["z"].mean()
    t = I.summ(pd.Series(zc.values * e / (zc ** 2).mean(), index=d.index) + b[1], lag)["nw_t"] if (zc ** 2).sum() > 0 else None
    fc, base = [], []
    for i in range(min_train, len(d)):
        tr = d.iloc[:i]
        A = np.column_stack([np.ones(i), tr["z"].values])
        bb = np.linalg.lstsq(A, tr["y"].values, rcond=None)[0]
        fc.append(bb[0] + bb[1] * d["z"].iloc[i])
        base.append(tr["y"].mean())
    yo = d["y"].iloc[min_train:].values
    fc, base = np.array(fc), np.array(base)
    r2 = 1 - ((yo - fc) ** 2).sum() / ((yo - base) ** 2).sum()
    timed = np.sign(fc) * yo
    static = np.sign(base) * yo
    hi = d["z"] > 0
    return {"months": len(d), "b": float(b[1]), "nw_t": t, "mean_y": float(d["y"].mean()),
            "y_when_z_pos": float(d["y"][hi].mean()), "y_when_z_neg": float(d["y"][~hi].mean()),
            "oos_months": len(yo), "oos_r2": float(r2), "timed_mean": float(timed.mean()), "static_mean": float(static.mean()),
            "timed_minus_static_t": I.summ(pd.Series(timed - static, index=d.index[min_train:]), lag)["nw_t"]}


def eb_pool(b: pd.Series, se: pd.Series) -> dict:
    """random-effects (DerSimonian-Laird) pooling of per-industry slopes: pooled mean, between-industry tau^2,
    share of the cross-industry dispersion that is more than sampling noise, and the shrunk slopes"""
    ok = b.notna() & se.notna() & (se > 0)
    b, se = b[ok], se[ok]
    if len(b) < 3:
        return {"industries": int(len(b))}
    w = 1 / se ** 2
    mu_fe = float((w * b).sum() / w.sum())
    Q = float((w * (b - mu_fe) ** 2).sum())
    k = len(b)
    tau2 = max(0.0, (Q - (k - 1)) / (w.sum() - (w ** 2).sum() / w.sum()))
    ws = 1 / (se ** 2 + tau2)
    mu = float((ws * b).sum() / ws.sum())
    shrink = (b * tau2 + mu * se ** 2) / (tau2 + se ** 2) if tau2 > 0 else pd.Series(mu, index=b.index)
    from scipy import stats as SS
    return {"industries": k, "pooled_b": mu, "pooled_t": float(mu / np.sqrt(1 / ws.sum())), "tau2": tau2, "Q": Q,
            "Q_p": float(1 - SS.chi2.cdf(Q, k - 1)), "I2": float(max(0.0, (Q - (k - 1)) / Q)) if Q > 0 else 0.0,
            "shrunk": {i: round(float(v), 4) for i, v in shrink.items()}}


def holm_bh(ps: dict) -> dict:
    from . import postv4 as PV
    return PV.multiple_testing(ps)


def save(obj: dict, path: str) -> None:
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, default=lambda x: None if isinstance(x, float) and np.isnan(x) else str(x))
