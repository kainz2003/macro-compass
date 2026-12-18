"""Phase D factor framework and walk-forward study (research only; nothing here feeds production).

Decision dates: month ends. Universe at t: S&P 500 members on t with a price on t. Every factor uses only data known
on t (SEC filings dated strictly before t; prices up to t). Signs are PRE-SPECIFIED (hypotheses from the literature),
not fitted, so a factor "works" only if its IC has the hypothesised sign.

Evaluation (all reported, nothing promoted):
  * monthly rank IC per factor and horizon (1, 3, 6, 12 months), Newey-West t-stat (lag h-1), Holm and
    Benjamini-Hochberg across every factor x horizon test;
  * walk-forward: 60-month train, 12-month test, embargo = 1 month; in each train window factors with IC t >= 1.5 in
    the hypothesised direction are equal-weighted; the test-period top quintile (equal weight, monthly) is simulated
    with btaudit.simulate_pit (delistings: last price / -30% / -100%) and costs (10 / 25 / 50 bp per unit turnover);
  * 12-month block bootstrap CI of the annualised excess return over the equal-weight member benchmark.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import store

PRICE_FACTORS = {"mom_12_1": 1, "mom_6_1": 1, "rev_1": 1, "lowvol": 1, "hi52": 1}
FUND_FACTORS = {"ey": 1, "bm": 1, "sy": 1, "fcfy": 1, "roa": 1, "gpa": 1, "accruals": 1, "asset_growth": 1,
                "rev_growth": 1, "droa": 1, "earn_mom": 1, "issuance": 1, "leverage": 1}
NONFIN_ONLY = {"sy", "fcfy", "gpa", "accruals", "rev_growth"}       # revenue / gross profit / cash-flow concepts
ITEMS = ["revenue", "gross_profit", "net_income", "ocf", "capex", "assets", "liabilities", "equity",
         "shares_outstanding", "deposits", "premiums"]
HORIZONS = (1, 3, 6, 12)


# ---------------------------------------------------------------- price factors
def price_factors(adj: pd.DataFrame, me: pd.DatetimeIndex) -> dict[str, pd.DataFrame]:
    m = adj.ffill(limit=5).reindex(me)
    d = adj.pct_change(fill_method=None)
    vol = d.rolling(252, min_periods=200).std().reindex(me)
    hi = adj.rolling(252, min_periods=200).max().reindex(me)
    return {"mom_12_1": m.shift(1) / m.shift(12) - 1, "mom_6_1": m.shift(1) / m.shift(6) - 1,
            "rev_1": -(m / m.shift(1) - 1), "lowvol": -vol, "hi52": m / hi}


# ---------------------------------------------------------------- point-in-time fundamentals
def pit_table(cmap: dict, tickers: list[str], me: pd.DatetimeIndex, force: bool = False) -> pd.DataFrame:
    """long table (date, ticker, item) -> value and the share-count date; cached in HIST_DIR"""
    from . import sec as S
    p = store.path("study", "pit_table.pkl.gz")
    if p.exists() and not force:
        t = pd.read_pickle(p)
        if set(tickers) <= set(t.attrs.get("tickers", [])) and (t.empty or t["date"].max() >= me.max()):
            return t
    rows = []
    for tk in tickers:
        v = cmap.get(tk, {})
        chain = [x["cik"] for x in v.get("predecessors", [])] + ([v["cik"]] if v.get("cik") else [])
        if not chain or not all(S.store.path("sec", f"{int(c):010d}.json.gz").exists() for c in chain):
            continue
        docs = [S.fetch(c) for c in chain]
        for d in me:
            for item, rec in S.pit_chain(docs, str(d.date()), ITEMS).items():
                rows.append((d, tk, item, rec["value"], rec["end"]))
    t = pd.DataFrame(rows, columns=["date", "ticker", "item", "value", "end"])
    t.attrs["tickers"] = list(tickers)
    pd.to_pickle(t, p)
    return t


def fundamental_factors(pt: pd.DataFrame, close: pd.DataFrame, adj: pd.DataFrame, me: pd.DatetimeIndex) -> dict[str, pd.DataFrame]:
    val = {k: g.pivot(index="date", columns="ticker", values="value").reindex(me) for k, g in pt.groupby("item")}
    send = pt[pt["item"] == "shares_outstanding"].pivot(index="date", columns="ticker", values="end").reindex(me)
    empty = pd.DataFrame(index=me)
    g = lambda k: val.get(k, empty)  # noqa: E731
    # market cap: shares_a * close_a * adj_t / adj_a  (a = share-count date, nearest trading day on or before)
    cf, af = close.ffill(limit=5), adj.ffill(limit=5)
    adj_me = af.reindex(me)
    mcap = pd.DataFrame(index=me, columns=send.columns, dtype=float)
    for tk in send.columns:
        if tk not in cf.columns:
            continue
        a = pd.to_datetime(send[tk])
        ok = a.notna()
        if not ok.any():
            continue
        pos = cf.index.searchsorted(a[ok].values, side="right") - 1
        valid = pos >= 0
        ca = np.full(ok.sum(), np.nan); aa = np.full(ok.sum(), np.nan)
        ca[valid] = cf[tk].values[pos[valid]]; aa[valid] = af[tk].values[pos[valid]]
        mcap.loc[ok[ok].index, tk] = g("shares_outstanding").loc[ok[ok].index, tk].values * ca * adj_me.loc[ok[ok].index, tk].values / aa
    mcap = mcap.where(mcap > 0)
    fin = (g("deposits").notna() | g("premiums").notna()).reindex(columns=mcap.columns, fill_value=False)
    A = g("assets").where(g("assets") > 0)
    roa = g("net_income") / A
    f = {"ey": g("net_income") / mcap, "bm": g("equity") / mcap, "sy": g("revenue") / mcap,
         "fcfy": (g("ocf") - g("capex")) / mcap, "roa": roa, "gpa": g("gross_profit") / A,
         "accruals": -(g("net_income") - g("ocf")) / A, "asset_growth": -(A / A.shift(12) - 1),
         "rev_growth": g("revenue") / g("revenue").shift(12).where(g("revenue").shift(12) > 0) - 1,
         "droa": roa - roa.shift(12), "earn_mom": (g("net_income") - g("net_income").shift(3)) / A,
         "issuance": -(g("shares_outstanding") / g("shares_outstanding").shift(12) - 1),
         "leverage": -g("liabilities") / A}
    for k in NONFIN_ONLY:
        f[k] = f[k].where(~fin.reindex_like(f[k]).fillna(False).astype(bool))
    f["_mcap"] = mcap
    return f


# ---------------------------------------------------------------- labels and statistics
def universe(members: pd.DataFrame, adj: pd.DataFrame, delist: dict) -> pd.DataFrame:
    """member on t, priced on t (last trade within 5 days) and not delisted on or before t"""
    me = members.index
    priced = adj.ffill(limit=5).reindex(me).reindex(columns=members.columns).notna()
    live = pd.DataFrame(True, index=me, columns=members.columns)
    for t, x in delist.items():                         # {ticker: last date} or {ticker: (last date, return)}
        d = x[0] if isinstance(x, (tuple, list)) else x
        if t in live:
            live.loc[live.index >= pd.Timestamp(d), t] = False
    return members & priced & live


def forward_returns(rets: pd.DataFrame, delist: dict, h: int) -> pd.DataFrame:
    """compounded return over the next h months; after a delisting the proceeds sit in cash (0); a missing month
    for a live stock leaves the label missing (counted, not filled)"""
    r = rets.copy()
    for t, (d, _) in delist.items():
        if t in r:
            r.loc[r.index > pd.Timestamp(d) + pd.offsets.MonthEnd(0), t] = 0.0
    lr = np.log1p(r)
    out = sum(lr.shift(-k) for k in range(1, h + 1))
    return np.expm1(out)


def zscore(x: pd.DataFrame, mask: pd.DataFrame) -> pd.DataFrame:
    x = x.reindex_like(mask).where(mask)
    lo, hi = x.quantile(0.01, axis=1), x.quantile(0.99, axis=1)
    x = x.clip(lo, hi, axis=0)
    return x.sub(x.mean(axis=1), axis=0).div(x.std(axis=1), axis=0)


def nw_t(x: pd.Series, lag: int) -> float | None:
    x = x.dropna()
    n = len(x)
    if n < 24:
        return None
    e = x - x.mean()
    s = (e ** 2).sum() / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * (e[k:].values * e[:-k].values).sum() / n
    return float(x.mean() / math.sqrt(s / n)) if s > 0 else None


def p_two_sided(t: float | None) -> float | None:
    return None if t is None else math.erfc(abs(t) / math.sqrt(2))


def holm(p: dict) -> dict:
    ks = sorted((k for k in p if p[k] is not None), key=lambda k: p[k])
    m, out, run = len(ks), {}, 0.0
    for i, k in enumerate(ks):
        run = max(run, min(1.0, (m - i) * p[k]))
        out[k] = run
    return out


def bh(p: dict) -> dict:
    ks = sorted((k for k in p if p[k] is not None), key=lambda k: p[k])
    m, out, run = len(ks), {}, 1.0
    for i in range(m - 1, -1, -1):
        run = min(run, p[ks[i]] * m / (i + 1))
        out[ks[i]] = run
    return out


def block_bootstrap_ci(x: pd.Series, block: int = 12, n: int = 2000, seed: int = 7) -> tuple[float, float] | None:
    x = x.dropna().values
    if len(x) < 2 * block:
        return None
    rng = np.random.default_rng(seed)
    nb = math.ceil(len(x) / block)
    stats = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + block) % len(x) for s in rng.integers(0, len(x), nb)])[: len(x)]
        stats.append(x[idx].mean() * 12)
    return float(np.quantile(stats, 0.025)), float(np.quantile(stats, 0.975))


# ---------------------------------------------------------------- study
def ic_series_safe(score: pd.DataFrame, label: pd.DataFrame, min_n: int = 100) -> pd.Series:
    from ..research import ic_series
    return ic_series(score, label, min_n=min_n)


def ic_table(z: dict, labels: dict, start: str) -> tuple[pd.DataFrame, dict]:
    from ..research import ic_series
    rows, series = [], {}
    for f, x in z.items():
        for h, lab in labels.items():
            ic = ic_series(x, lab, min_n=100).loc[start:]
            series[(f, h)] = ic
            t = nw_t(ic, max(h - 1, 1))
            rows.append({"factor": f, "h": h, "months": int(ic.notna().sum()), "mean_ic": float(ic.mean()) if ic.notna().any() else None,
                         "ic_hit": float((ic.dropna() > 0).mean()) if ic.notna().any() else None, "nw_t": t, "p": p_two_sided(t)})
    df = pd.DataFrame(rows)
    keys = list(zip(df.factor, df.h))
    pv = dict(zip(keys, df.p))
    hp, bp = holm(pv), bh(pv)
    df["p_holm"] = [hp.get(k) for k in keys]
    df["q_bh"] = [bp.get(k) for k in keys]
    yp = by(pv)
    df["q_by"] = [yp.get(k) for k in keys]
    return df, series


def by(p: dict) -> dict:
    """Benjamini-Yekutieli: valid under any dependence (overlapping horizons of the same factor are correlated)"""
    m = len([k for k in p if p[k] is not None])
    c = sum(1 / i for i in range(1, m + 1)) if m else 1
    return {k: min(1.0, v * c) for k, v in bh(p).items()}


BORROW_BPS_YR = (25, 100, 300)      # general collateral / warm / hard-to-borrow: no borrow data -> sensitivity only


def _staggered(formed: dict, dates: list, K: int, delist: dict | None = None) -> dict:
    """holding period K months as K overlapping tranches (Jegadeesh-Titman): weights = mean of the last K formations.
    A name that delisted on or before d sits in cash inside its old tranche (its delisting return was booked in the
    month it exited)."""
    gone = {t: pd.Timestamp(x[0]) for t, x in (delist or {}).items()}
    out = {}
    for i, d in enumerate(dates):
        trs = [formed[x] for x in dates[max(0, i - K + 1): i + 1] if x in formed]
        if not trs:
            continue
        w: dict = {}
        for tr in trs:
            for t, x in tr.items():
                k = "_cash" if t in gone and gone[t] <= d else t
                w[k] = w.get(k, 0) + x / len(trs)
        out[d] = w
    return out


def walk_forward(z: dict, ic1: dict, mask: pd.DataFrame, rets: pd.DataFrame, delist: dict, start: str,
                 train: int = 60, test: int = 12, t_min: float = 1.5, q: float = 0.2, holds=(1, 3, 12),
                 mcap: pd.DataFrame | None = None) -> dict:
    """Factor selection on train-window 1-month ICs (labels end inside the embargo month: no overlap with the
    test). Test months with no selected factor hold the benchmark (excess 0), never stale weights. Long top
    quintile and short bottom quintile are simulated separately with btaudit.simulate_pit; the short leg pays borrow
    (sensitivity: 25 / 100 / 300 bp a year) and both legs pay trading costs via cost_runs."""
    from ..btaudit import cost_runs, simulate_pit, walk_forward as folds, DELISTING_MODES
    dates = [d for d in mask.index if str(d.date()) >= start]
    top, bot, picks = {}, {}, []
    bench = {d: {t: 1 / mask.loc[d].sum() for t in mask.columns[mask.loc[d]]} for d in dates if mask.loc[d].sum()}
    cw = None
    if mcap is not None:
        mc = mcap.reindex_like(mask).where(mask)
        cw = {d: (mc.loc[d].dropna() / mc.loc[d].sum()).to_dict() for d in dates if mc.loc[d].notna().sum() >= 100}
    for fo in folds(dates, train, test, embargo=1):
        tr0, tr1 = fo["train"]
        chosen = [f for f in z if (lambda s: s is not None and s >= t_min)(nw_t(ic1[f].loc[tr0:tr1], 1))]
        picks.append({"test": [str(fo["test"][0].date()), str(fo["test"][1].date())], "factors": chosen})
        for d in [x for x in dates if fo["test"][0] <= x <= fo["test"][1]]:
            comp = pd.concat([z[f].loc[d] for f in chosen], axis=1).mean(axis=1, skipna=True) if chosen else pd.Series(dtype=float)
            comp = comp[mask.loc[d].reindex(comp.index, fill_value=False)].dropna()
            if len(comp) < 100:
                top[d] = bot[d] = bench[d]                            # no signal: benchmark, excess 0
                continue
            hi, lo = comp[comp >= comp.quantile(1 - q)].index, comp[comp <= comp.quantile(q)].index
            top[d], bot[d] = {t: 1 / len(hi) for t in hi}, {t: 1 / len(lo) for t in lo}
    if not top:
        return {"folds": picks, "note": "no test months"}
    td = sorted(top)
    R = rets.loc[rets.index[(rets.index >= td[0]) & (rets.index <= td[-1] + pd.offsets.MonthEnd(1))]]
    out = {"folds": picks, "test_start": str(td[0].date()), "test_end": str(td[-1].date()),
           "months_without_signal": sum(1 for d in td if top[d] is bench.get(d))}
    for K in holds:
        L, S = _staggered(top, td, K, delist), _staggered(bot, td, K, delist)
        B = {d: bench[d] for d in td}
        res = {}
        for mode in DELISTING_MODES:
            sl, ss, sb = (simulate_pit(w, R, delist, mode, 0.0) for w in (L, S, B))
            g_l, g_s, g_b = sl["returns"]["gross"], ss["returns"]["gross"], sb["returns"]["gross"]
            ex = g_l - g_b
            ls_gross = g_l - g_s
            ls_to = sl["returns"]["turnover"] + ss["returns"]["turnover"]
            res[mode] = {"long": sl["metrics"], "benchmark_ew": sb["metrics"], "excess_ew_ann_mean": float(ex.mean() * 12),
                         "excess_ew_ci95": block_bootstrap_ci(ex), "long_costs": cost_runs(g_l, sl["returns"]["turnover"]),
                         "long_avg_turnover": float(sl["returns"]["turnover"].mean()),
                         "long_short": {f"borrow_{b}bp": cost_runs(ls_gross - b / 1e4 / 12, ls_to, bps=(10.0, 25.0)) for b in BORROW_BPS_YR},
                         "long_short_ci95_gross": block_bootstrap_ci(ls_gross),
                         "delisting_events": len(sl["delisting_events"]) + len(ss["delisting_events"])}
            if cw:
                C = {d: cw[d] for d in td if d in cw}
                if C:
                    sc = simulate_pit(C, R, delist, mode, 0.0)["returns"]["gross"]
                    res[mode]["excess_cw_ann_mean"] = float((g_l - sc).reindex(g_l.index).mean() * 12)
        out[f"hold_{K}m"] = res
    return out
