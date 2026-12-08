"""Factor research and weight validation for the industry/sector composite (research only).

Production composite under test (config.INDUSTRY_WEIGHTS / SECTOR_WEIGHTS): cycle fit 40%, momentum 35%,
trend 25%, each a cross-sectional z-score clipped at +-2.5, re-weighted over available factors.

HYPOTHESIS (fixed before testing): a higher composite score predicts higher forward return relative to the
cross-sectional average of the industry universe.
  primary horizon  1 month (non-overlapping); robustness 3, 6, 12 months (overlapping, HAC-corrected)
  primary metric   mean monthly Spearman IC of score vs forward relative return
  benchmark        the existing production weights; also equal weights, single-factor models, an equal-weight
                   static allocation and the market
  portfolio check  top-quintile equal-weight long-only industries, monthly, 10 bp costs (backtest.simulate)

PROTOCOL
  1. Exploration period: everything before the final holdout (default: last 120 months, untouched until the
     single confirmation run). Factor diagnostics, ablations and walk-forward use exploration data only.
  2. Walk-forward (expanding window, yearly refits, >= 120 training months). At each refit the recency scheme
     (equal, half-life 5/10/15/20y, rolling 10/20y) is chosen on an inner validation slice (last 60 training
     months), then the weights are re-fit on the full training window. Training labels overlapping the test
     start are purged and an embargo of h months is applied.
  3. Weight grid: the simplex in steps of 0.1 over the three production factors (66 configurations); no
     brute-force search. Selection rule: highest weighted mean IC, then among configurations within one
     standard error, the one closest (L1) to the production weights.
  4. Regime-specific variant: per-phase mean IC shrunk to the global mean with prior strength k in
     {24, 60, 120} months, chosen on validation.
  5. Holdout confirmation, once: the procedure re-run on all exploration data, frozen, evaluated on the holdout.
  6. Overfitting controls: PBO (CSCV) over the 66 configurations, deflated Sharpe with the cumulative number of
     configurations in the registry, White's Reality Check (primary) and Hansen's SPA (reported; over-rejects on
     persistent series, see tests).
DECISION: production weights are retained unless every criterion in decide() holds.
"""
from __future__ import annotations

import argparse
import json
import logging
import subprocess
from datetime import datetime, timezone
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest, config, scoring, stats
from . import research_data as rd

log = logging.getLogger("compass")
FACTORS = ["regime", "momentum", "trend"]
HORIZONS = [1, 3, 6, 12]
SCHEMES = {"equal": None, "hl5": 60, "hl10": 120, "hl15": 180, "hl20": 240, "roll10": -120, "roll20": -240}
SHRINK_K = [24, 60, 120]


# ------------------------------------------------------------------ features (point in time)
def zx(df: pd.DataFrame) -> pd.DataFrame:
    """Row-wise cross-sectional z-score clipped at 2.5 (same as scoring.z: ddof=0, needs >= 3 values)."""
    m, s, n = df.mean(axis=1), df.std(axis=1, ddof=0), df.notna().sum(axis=1)
    z = df.sub(m, axis=0).div(s.replace(0, np.nan), axis=0).clip(-2.5, 2.5)
    return z.where(n >= 3, np.nan)


def features(rets: pd.DataFrame, sector: dict, regime: pd.DataFrame | None, bm_annual: pd.DataFrame | None = None) -> dict:
    """All values at month t use returns up to and including t, regimes known at t, BE/ME published by t."""
    idx = (1 + rets.fillna(0)).cumprod().where(rets.notna().cumsum() > 0)
    m12 = idx.shift(1) / idx.shift(12) - 1                      # months t-11 .. t-1 (skip the latest month)
    m6 = idx / idx.shift(6) - 1
    tr = idx / idx.rolling(10, min_periods=10).mean() - 1       # ~200 trading days
    mom = 0.6 * zx(m12).fillna(0) + 0.4 * zx(m6).fillna(0)
    mom = mom.where(zx(m12).notna() | zx(m6).notna())
    out = {"mom_12_1": m12, "mom_6m": m6, "momentum": mom, "trend": tr}
    if regime is not None:
        reg = pd.DataFrame(np.nan, index=rets.index, columns=rets.columns)
        for t, row in regime.reindex(rets.index).iterrows():
            if row.get("phase") and not (isinstance(row.get("phase"), float)):
                tilts = scoring.sector_tilts(row["phase"], int(row["infl_dir"]) if pd.notna(row["infl_dir"]) else 0)
                reg.loc[t] = [tilts.get(sector.get(c), np.nan) if sector.get(c) else np.nan for c in rets.columns]
        out["regime"] = reg
    if bm_annual is not None:
        bm = pd.DataFrame(np.nan, index=rets.index, columns=rets.columns)
        cols = [c for c in rets.columns if c in bm_annual.columns]
        for y, row in bm_annual.iterrows():                       # BE/ME of year y usable July y .. June y+1
            months = pd.period_range(f"{y.year}-07", f"{y.year + 1}-06", freq="M")
            months = [m for m in months if m in bm.index]
            if months:
                bm.loc[months, cols] = row[cols].values
        out["value"] = np.log(bm.where(bm > 0))
    return out


def fwd_rel(rets: pd.DataFrame, h: int) -> pd.DataFrame:
    """Forward h-month compounded return relative to the cross-sectional mean (label for month t)."""
    lr = np.log1p(rets)
    f = sum(lr.shift(-k) for k in range(1, h + 1))
    f = np.expm1(f).where(rets.shift(-h).notna())
    return f.sub(f.mean(axis=1), axis=0)


# ------------------------------------------------------------------ IC machinery
def ic_series(score: pd.DataFrame, label: pd.DataFrame, min_n: int = 8) -> pd.Series:
    s, l = score.align(label, join="inner")
    mask = s.notna() & l.notna()
    rs = s.where(mask).rank(axis=1)
    rl = l.where(mask).rank(axis=1)
    rs, rl = rs.sub(rs.mean(axis=1), axis=0), rl.sub(rl.mean(axis=1), axis=0)
    ic = (rs * rl).sum(axis=1) / np.sqrt((rs ** 2).sum(axis=1) * (rl ** 2).sum(axis=1))
    return ic.where(mask.sum(axis=1) >= min_n)


def composite(z: dict, w: dict) -> pd.DataFrame:
    num = sum(z[k].fillna(0) * w[k] for k in w if w[k])
    den = sum(z[k].notna() * w[k] for k in w if w[k])
    return num / den.where(den > 0)


def grid(step: float = 0.1) -> list[dict]:
    n = int(round(1 / step))
    return [{"regime": round(a * step, 4), "momentum": round(b * step, 4), "trend": round((n - a - b) * step, 4)}
            for a, b in product(range(n + 1), repeat=2) if a + b <= n]


def ic_matrix(z: dict, label: pd.DataFrame, configs: list[dict]) -> pd.DataFrame:
    return pd.DataFrame({i: ic_series(composite(z, w), label) for i, w in enumerate(configs)})


def recency_weights(n: int, scheme) -> np.ndarray:
    if scheme is None:
        return np.ones(n)
    if scheme < 0:
        w = np.zeros(n)
        w[-min(n, -scheme):] = 1
        return w
    return 0.5 ** ((n - 1 - np.arange(n)) / scheme)


def select(icm: pd.DataFrame, configs: list[dict], scheme, prod: dict) -> int:
    """Highest recency-weighted mean IC; within one standard error, the configuration closest to production."""
    x = icm.dropna(how="all")
    if len(x) < 24:
        return min(range(len(configs)), key=lambda i: _l1(configs[i], prod))
    w = recency_weights(len(x), scheme)
    vals = x.to_numpy()
    ok = ~np.isnan(vals)
    m = (np.nan_to_num(vals) * w[:, None]).sum(0) / (ok * w[:, None]).sum(0)
    best = int(np.nanargmax(m))
    se = stats.newey_west_t(vals[:, best]).get("se") or 0
    near = [i for i in range(len(configs)) if m[i] >= m[best] - se]
    return min(near, key=lambda i: (_l1(configs[i], prod), -m[i]))


def _l1(a, b):
    return sum(abs(a[k] - b[k]) for k in FACTORS)


def purge_cut(test_start: int, h: int) -> int:
    """Last usable training row index (exclusive) before a test starting at row test_start: labels of row t
    cover t+1..t+h, so rows >= test_start - h overlap the test; an embargo of h more rows is added."""
    return max(0, test_start - h - h)


# ------------------------------------------------------------------ walk-forward
def walk_forward(icm: pd.DataFrame, configs: list[dict], prod: dict, h: int, end: int, phases: pd.Series | None = None,
                 min_train: int = 120, step: int = 12, val: int = 60) -> dict:
    """icm rows = months (exploration only, up to row `end`). Returns OOS IC per month for the procedure."""
    rows = []
    sel_hist = []
    base_i = min(range(len(configs)), key=lambda i: _l1(configs[i], prod))
    for ts in range(min_train + 2 * h, end, step):
        te = min(end, ts + step)
        cut = purge_cut(ts, h)
        train = icm.iloc[:cut]
        if train.dropna(how="all").shape[0] < min_train:
            continue
        # inner validation to choose the recency scheme
        vcut = purge_cut(len(train) - val, h)
        best_s, best_v = "equal", -np.inf
        for name, sc in SCHEMES.items():
            i = select(train.iloc[:vcut], configs, sc, prod)
            v = np.nanmean(train.iloc[len(train) - val:, i])
            if v > best_v + 1e-12:
                best_s, best_v = name, v
        gi = select(train, configs, SCHEMES[best_s], prod)
        # regime-specific shrinkage variant (k chosen on the same validation slice)
        reg_pick = None
        if phases is not None:
            ph = phases.reindex(icm.index)
            best_k, best_kv = None, -np.inf
            for k in SHRINK_K:
                v = _regime_eval(train.iloc[:vcut], ph.iloc[:vcut], train.iloc[len(train) - val:], ph.iloc[len(train) - val:len(train)], k)
                if v > best_kv:
                    best_k, best_kv = k, v
            reg_pick = _regime_fit(train, ph.iloc[:cut], best_k)
        for t in range(ts, te):
            r = {"month": icm.index[t], "selected": icm.iat[t, gi], "baseline": icm.iat[t, base_i], "config": gi, "scheme": best_s}
            if reg_pick is not None:
                p = phases.reindex(icm.index).iloc[t]
                r["regime_model"] = icm.iat[t, reg_pick.get(p, gi)] if isinstance(p, str) else icm.iat[t, gi]
            rows.append(r)
        sel_hist.append({"from": str(icm.index[ts]), "scheme": best_s, "weights": configs[gi]})
    return {"oos": pd.DataFrame(rows).set_index("month") if rows else pd.DataFrame(), "selections": sel_hist}


def _regime_means(icm, ph, k):
    glob = icm.mean()
    out = {}
    for p in ["Recovery", "Expansion", "Slowdown", "Contraction"]:
        sub = icm[ph.values == p]
        n = sub.dropna(how="all").shape[0]
        out[p] = (n * sub.mean() + k * glob) / (n + k) if n else glob
    return out


def _regime_fit(icm, ph, k):
    return {p: int(np.nanargmax(m.values)) for p, m in _regime_means(icm, ph, k).items()}


def _regime_eval(tr, tph, va, vph, k):
    pick = _regime_fit(tr, tph, k)
    vals = [va.iat[i, pick.get(p, 0)] for i, p in enumerate(vph.values) if isinstance(p, str)]
    return np.nanmean(vals) if vals else -np.inf


# ------------------------------------------------------------------ factor diagnostics (exploration only)
def factor_report(feats: dict, rets: pd.DataFrame, phases: pd.Series | None, end_month) -> dict:
    out, keys = {}, [k for k in ("regime", "momentum", "mom_12_1", "mom_6m", "trend", "value") if k in feats]
    z = {k: zx(feats[k]) for k in keys}
    for k in keys:
        out[k] = {}
        for h in HORIZONS:
            lab = fwd_rel(rets, h)
            ic = ic_series(z[k], lab).loc[:end_month].dropna()
            if len(ic) < 24:
                out[k][h] = {"n": len(ic), "note": "insufficient observations"}
                continue
            nw = stats.newey_west_t(ic.values, lags=max(h - 1, stats.andrews_lags(ic.values)))
            sc = z[k].loc[:end_month]
            q_hi = lab.loc[:end_month].where(sc.ge(sc.quantile(0.8, axis=1), axis=0)).mean(axis=1)
            q_lo = lab.loc[:end_month].where(sc.le(sc.quantile(0.2, axis=1), axis=0)).mean(axis=1)
            spread = (q_hi - q_lo).dropna()
            dec = ic.groupby((ic.index.year // 10) * 10).mean()
            row = {"n": len(ic), "first": str(ic.index[0]), "mean_ic": nw["mean"], "t_hac": nw["t"],
                   "ic_ir": float(ic.mean() / ic.std() * np.sqrt(12 / h)) if ic.std() > 0 else None,
                   "hit_rate": float((ic > 0).mean()), "q5_q1_annual": float(spread.mean() * 12 / h) if len(spread) else None,
                   "ci95": stats.block_bootstrap_ci(ic.values, overlap=h, reps=500), "by_decade": {int(d): round(v, 4) for d, v in dec.items()},
                   "positive_decades": f"{int((dec > 0).sum())}/{len(dec)}"}
            if phases is not None:
                ph = phases.reindex(ic.index)
                row["by_phase"] = {p: {"mean_ic": round(float(ic[ph == p].mean()), 4), "n": int((ph == p).sum())}
                                   for p in ["Recovery", "Expansion", "Slowdown", "Contraction"] if (ph == p).sum() >= 12}
            out[k][h] = row
    corr = {a: {b: round(float(ic_series(z[a], z[b], min_n=8).loc[:end_month].mean()), 3) for b in keys} for a in keys}
    lab1 = fwd_rel(rets, 1).loc[:end_month]
    prod_keys = [k for k in FACTORS if k in z]
    fm = fama_macbeth({k: z[k].loc[:end_month] for k in prod_keys + (["value"] if "value" in z else [])}, lab1)
    prod = {k: config.INDUSTRY_WEIGHTS[k] for k in prod_keys}
    base = ic_series(composite({k: z[k] for k in prod_keys}, prod), lab1).dropna()
    abl = {}
    for k in prod_keys:
        w = {kk: v for kk, v in prod.items() if kk != k}
        alt = ic_series(composite({kk: z[kk] for kk in w}, w), lab1).dropna()
        d = (base - alt).dropna()
        nw = stats.newey_west_t(d.values)
        abl[k] = {"ic_with": round(float(base.mean()), 5), "ic_without": round(float(alt.mean()), 5), "difference": nw["mean"],
                  "t_hac": nw["t"], "verdict": "adds information" if (nw["t"] or 0) > 2 else
                  ("hurts" if (nw["t"] or 0) < -2 else "no significant contribution")}
    return {"factors": out, "correlations": corr, "fama_macbeth": fm, "ablation": abl}


def fama_macbeth(z: dict, label: pd.DataFrame) -> dict:
    keys = list(z)
    coefs = []
    for t in label.index:
        X = np.column_stack([z[k].loc[t].values if t in z[k].index else np.full(label.shape[1], np.nan) for k in keys])
        y = label.loc[t].values
        ok = ~np.isnan(X).any(1) & ~np.isnan(y)
        if ok.sum() < len(keys) + 5:
            continue
        A = np.column_stack([np.ones(ok.sum()), X[ok]])
        coefs.append(np.linalg.lstsq(A, y[ok], rcond=None)[0][1:])
    if len(coefs) < 24:
        return {"note": "insufficient months", "n": len(coefs)}
    C = np.array(coefs)
    return {k: {"coef_monthly": float(C[:, i].mean()), "t_hac": stats.newey_west_t(C[:, i])["t"]} for i, k in enumerate(keys)} | {"n": len(C)}


# ------------------------------------------------------------------ portfolio evaluation (reuses backtest.simulate)
def portfolio_eval(score: pd.DataFrame, rets: pd.DataFrame, months: pd.PeriodIndex, lag: int = 0, quantile: float = 0.2) -> dict:
    px = (1 + rets.fillna(0)).cumprod()
    px.index = px.index.to_timestamp(how="end").normalize()
    targets = []
    for m in months:
        if m not in score.index:
            continue
        row = score.loc[m].dropna()
        if len(row) < 5:
            continue
        top = row[row >= row.quantile(1 - quantile)].index
        sd = m.to_timestamp(how="end").normalize() - (pd.Timedelta(days=1) if lag == 0 else pd.Timedelta(0))
        targets.append((sd, {c: 1 / len(top) for c in top}, {}))
    res = backtest.simulate(px, targets, None, cost_bps=config.BACKTEST["cost_bps"], band=0.0, lag=1)
    if len(res["nav"]) < 3:
        return {"note": "too few periods"}
    nav = pd.Series(res["nav"], index=pd.DatetimeIndex(res["dates"]))
    mr = nav.pct_change().dropna()
    m = backtest.metrics(res["nav"], res["dates"])
    m["sharpe"] = stats.sharpe(mr.values)            # monthly data: annualise with 12
    vol = mr.std(ddof=1) * np.sqrt(12)
    m["volatility"] = float(vol)
    m["turnover_per_rebalance"] = float(np.mean([p["turnover"] for p in res["periods"]]))
    m["monthly"] = mr
    return m


def factor_regression(r: pd.Series, factors: pd.DataFrame | None) -> dict:
    if factors is None:
        return {"note": "no conventional factor data (Fama-French) for this dataset"}
    f = factors.copy()
    f.index = f.index.to_timestamp(how="end").normalize()
    df = pd.concat([r.rename("r"), f], axis=1, join="inner").dropna()
    cols = [c for c in ("Mkt-RF", "SMB", "HML", "RMW", "CMA", "UMD") if c in df]
    if len(df) < 36:
        return {"note": f"only {len(df)} overlapping months"}
    y = df.r - df.get("RF", 0)
    X = np.column_stack([np.ones(len(df))] + [df[c] for c in cols])
    beta, *_ = np.linalg.lstsq(X, y.values, rcond=None)
    resid = y.values - X @ beta
    # alpha HAC t via the series alpha + resid (Newey-West on intercept-equivalent)
    nw = stats.newey_west_t(beta[0] + resid)
    return {"alpha_annual": float(beta[0] * 12), "alpha_t_hac": nw["t"], "betas": dict(zip(cols, map(float, beta[1:]))), "n": len(df)}


# ------------------------------------------------------------------ decision rule
def decide(h: dict) -> dict:
    checks = {
        "holdout IC improvement significant (HAC t > 2)": (h.get("ic_diff_t") or 0) > 2,
        "Reality Check rejects 'no config beats production' (p < 0.05)": (h.get("rc_p") is not None and h["rc_p"] < 0.05),
        "PBO below 0.5": (h.get("pbo") is not None and h["pbo"] < 0.5),
        "deflated Sharpe above 0.95": (h.get("dsr") is not None and h["dsr"] > 0.95),
        "improves in at least 3 of 4 regimes": (h.get("regimes_improved") or 0) >= 3,
        "turnover no more than 1.5x production": (h.get("turnover_ratio") is not None and h["turnover_ratio"] <= 1.5),
        "beats equal weights and momentum-only in holdout": bool(h.get("beats_simple")),
        "candidate differs from production weights": bool(h.get("differs")),
    }
    ok = all(checks.values())
    return {"promote": ok, "checks": checks,
            "verdict": "Candidate weights meet every criterion; eligible for promotion after review." if ok else
            "Retain existing production weights: evidence of improvement is insufficient (see failed checks)."}


# ------------------------------------------------------------------ run
def run(ds: dict, regime: pd.DataFrame | None, out_dir: Path, holdout_months: int = 120, label: str = "",
        registry_path: Path | None = None, coverage: list | None = None) -> dict:
    rets = ds["returns"]
    sector = ds.get("sector") or rd.F49_SECTOR
    rets = rets[[c for c in rets.columns if c in sector or ds["source"] == "french"]]
    feats = features(rets, sector, regime, ds.get("bm_annual"))
    have = [k for k in FACTORS if k in feats]
    z = {k: zx(feats[k]) for k in have}
    common = pd.concat([z[k].notna().sum(axis=1) >= 8 for k in have], axis=1).all(axis=1)
    months = common[common].index
    prod = {k: config.INDUSTRY_WEIGHTS[k] for k in FACTORS}
    res = {"label": label, "source": ds["source"], "investable": ds.get("investable"), "data_hash": ds.get("hash"),
           "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "code_version": _code_version(),
           "hypothesis": "higher composite score -> higher forward return relative to the industry average",
           "primary": {"horizon_months": 1, "metric": "mean Spearman IC", "benchmark": "production weights"},
           "coverage": coverage or [], "production_weights": prod}
    if len(months) < 120 + holdout_months // 2 or set(have) != set(FACTORS):
        res["status"] = "insufficient"
        res["reason"] = (f"{len(months)} months with all three production factors (need >= {120 + holdout_months // 2}); "
                         f"factors available: {have}")
        res["decision"] = {"promote": False, "verdict": "Inconclusive: sample too short or factors missing. Production weights retained."}
        if months.size >= 24:
            res["factor_report"] = factor_report(feats, rets.loc[months[0]:], None, months[-1])
        return _finish(res, out_dir, registry_path, n_configs=0)
    hold_start = months[-holdout_months]
    explore = months[months < hold_start]
    phases = regime["phase"] if regime is not None else None
    res["periods"] = {"sample": [str(months[0]), str(months[-1])], "exploration": [str(explore[0]), str(explore[-1])],
                      "holdout": [str(hold_start), str(months[-1])]}
    res["factor_report"] = factor_report(feats, rets.loc[months[0]:], phases, explore[-1])
    configs = grid()
    lab1 = fwd_rel(rets, 1)
    icm = ic_matrix({k: z[k].loc[months] for k in FACTORS}, lab1.loc[months], configs)
    ex_rows = len(explore)
    wf = walk_forward(icm, configs, prod, 1, ex_rows, phases)
    oos = wf["oos"]
    eq_i = min(range(len(configs)), key=lambda i: _l1(configs[i], {k: 1 / 3 for k in FACTORS}))
    simple = {"equal": eq_i, "momentum_only": configs.index({"regime": 0.0, "momentum": 1.0, "trend": 0.0}),
              "trend_only": configs.index({"regime": 0.0, "momentum": 0.0, "trend": 1.0}),
              "regime_only": configs.index({"regime": 1.0, "momentum": 0.0, "trend": 0.0})}
    wf_sum = {}
    if len(oos):
        for c in ("selected", "baseline", "regime_model"):
            if c in oos:
                wf_sum[c] = _ic_summary(oos[c])
        for nme, i in simple.items():
            wf_sum[nme] = _ic_summary(icm.iloc[:ex_rows][i].reindex(oos.index))
        d = (oos.selected - oos.baseline).dropna()
        wf_sum["selected_minus_baseline"] = stats.newey_west_t(d.values)
        wf_sum["schemes_chosen"] = pd.Series([s["scheme"] for s in wf["selections"]]).value_counts().to_dict()
    res["walk_forward"] = {"summary": wf_sum, "selections": wf["selections"]}
    # final model: procedure on all exploration data, then frozen
    vcut = purge_cut(ex_rows - 60, 1)
    best_s, best_v = "equal", -np.inf
    for name, sc in SCHEMES.items():
        i = select(icm.iloc[:vcut], configs, sc, prod)
        v = np.nanmean(icm.iloc[ex_rows - 60:ex_rows, i])
        if v > best_v + 1e-12:
            best_s, best_v = name, v
    fin = select(icm.iloc[:purge_cut(ex_rows, 1)], configs, SCHEMES[best_s], prod)
    cand = configs[fin]
    base_i = min(range(len(configs)), key=lambda i: _l1(configs[i], prod))
    # weight uncertainty: block-bootstrap the exploration months and re-select
    rng = np.random.default_rng(11)
    exm = icm.iloc[:ex_rows]
    boot_w = [configs[select(exm.iloc[ix].reset_index(drop=True), configs, None, prod)]
              for ix in stats.stationary_bootstrap_idx(ex_rows, stats.auto_block(exm.iloc[:, base_i].fillna(0).values), rng, 200)]
    bw = pd.DataFrame(boot_w)
    res["candidate"] = {"weights": cand, "scheme": best_s,
                        "bootstrap_weights": {k: {"mean": round(float(bw[k].mean()), 3), "p05": float(bw[k].quantile(0.05)),
                                                  "p95": float(bw[k].quantile(0.95))} for k in FACTORS}}
    # holdout, once
    hold = icm.iloc[ex_rows:]
    d = (hold[fin] - hold[base_i]).dropna()
    nwd = stats.newey_west_t(d.values)
    score_c = composite({k: z[k] for k in FACTORS}, cand)
    score_b = composite({k: z[k] for k in FACTORS}, prod)
    hm = months[months >= hold_start]
    pc, pb = portfolio_eval(score_c, rets, hm), portfolio_eval(score_b, rets, hm)
    pm = portfolio_eval(composite({k: z[k] for k in FACTORS}, configs[simple["momentum_only"]]), rets, hm)
    ew = portfolio_eval(pd.DataFrame(1.0, index=rets.index, columns=rets.columns).where(rets.notna()), rets, hm, quantile=1.0)
    lag1 = portfolio_eval(score_b, rets, hm, lag=1)
    reg_impr = None
    if phases is not None:
        ph = phases.reindex(hold.index)
        reg_impr = sum(1 for p in ["Recovery", "Expansion", "Slowdown", "Contraction"]
                       if (ph == p).sum() >= 6 and hold[fin][ph == p].mean() > hold[base_i][ph == p].mean())
    # overfitting controls on exploration long-short returns of every configuration
    ls = _long_short_matrix({k: z[k] for k in FACTORS}, configs, rets, explore)
    pbo = stats.pbo_cscv(ls.to_numpy(), n_splits=16)
    srs = ls.apply(lambda c: c.mean() / c.std(ddof=1) if c.std(ddof=1) > 0 else np.nan)
    n_total = _registry_total(registry_path) + len(configs) * len(SCHEMES)
    sel = ls[fin]
    dsr = stats.deflated_sharpe(float(srs[fin]), len(sel), n_total, float(np.nanvar(srs)), float(sel.skew()), float(sel.kurt() + 3))
    rc = stats.spa_test((hold.drop(columns=[base_i]).sub(hold[base_i], axis=0)).dropna().to_numpy(), reps=1000)
    simp_ok = all(hold[fin].mean() > hold[simple[s]].mean() for s in ("equal", "momentum_only"))
    hres = {"ic_candidate": _ic_summary(hold[fin]), "ic_production": _ic_summary(hold[base_i]),
            **{f"ic_{s}": _ic_summary(hold[i]) for s, i in simple.items()},
            "ic_diff": nwd["mean"], "ic_diff_t": nwd["t"], "rc_p": rc.get("rc_p"), "spa_p": rc.get("spa_p"),
            "pbo": pbo.get("pbo"), "pbo_detail": pbo, "dsr": dsr.get("dsr"), "dsr_detail": dsr, "n_configs_cumulative": n_total,
            "regimes_improved": reg_impr,
            "turnover_ratio": (pc.get("turnover_per_rebalance") or 0) / pb["turnover_per_rebalance"] if pb.get("turnover_per_rebalance") else None,
            "beats_simple": simp_ok, "differs": fin != base_i,
            "portfolio": {n: _pf(p) for n, p in (("candidate", pc), ("production", pb), ("momentum_only", pm), ("equal_weight_all", ew),
                                                 ("production_trade_next_month", lag1))},
            "factor_regression": {"production": factor_regression(pb.get("monthly"), ds.get("factors")) if "monthly" in pb else None,
                                  "momentum_only": factor_regression(pm.get("monthly"), ds.get("factors")) if "monthly" in pm else None},
            "sharpe_ci_production": stats.block_bootstrap_ci(pb["monthly"].values, stat=lambda x: x.mean() / x.std(ddof=1) * np.sqrt(12)) if "monthly" in pb else None}
    if ds.get("benchmarks"):
        hres["benchmarks"] = {b: _pf_series(s.loc[hm[0]:hm[-1]]) for b, s in ds["benchmarks"].items()}
    elif ds.get("factors") is not None:
        f = ds["factors"].loc[hm[0]:hm[-1]]
        hres["benchmarks"] = {"US market (Fama-French Mkt)": _pf_series(f["Mkt-RF"] + f["RF"])}
    res["holdout"] = hres
    res["decision"] = decide(hres)
    res["status"] = "complete"
    return _finish(res, out_dir, registry_path, n_configs=len(configs) * len(SCHEMES))


def _long_short_matrix(z, configs, rets, months):
    lab = fwd_rel(rets, 1)
    cols = {}
    for i, w in enumerate(configs):
        sc = composite(z, w).loc[months]
        l = lab.loc[months]
        hi = l.where(sc.ge(sc.quantile(0.8, axis=1), axis=0)).mean(axis=1)
        lo = l.where(sc.le(sc.quantile(0.2, axis=1), axis=0)).mean(axis=1)
        cols[i] = hi - lo
    return pd.DataFrame(cols).dropna()


def _ic_summary(s):
    s = pd.Series(s).dropna()
    if len(s) < 3:
        return {"n": len(s)}
    nw = stats.newey_west_t(s.values)
    return {"mean_ic": nw["mean"], "t_hac": nw["t"], "hit_rate": float((s > 0).mean()), "n": len(s)}


def _pf(p):
    return {k: v for k, v in p.items() if k != "monthly"} if isinstance(p, dict) else p


def _pf_series(r):
    r = r.dropna()
    if len(r) < 3:
        return {"n": len(r)}
    nav = (1 + r).cumprod()
    yrs = len(r) / 12
    return {"total_return": float(nav.iloc[-1] - 1), "cagr": float(nav.iloc[-1] ** (1 / yrs) - 1), "volatility": float(r.std(ddof=1) * np.sqrt(12)),
            "sharpe": stats.sharpe(r.values), "max_drawdown": float((nav / nav.cummax() - 1).min())}


def _code_version():
    import os
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"][:12]
    try:
        return subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:  # noqa: BLE001
        return None


def _registry_total(path):
    if not path or not Path(path).exists():
        return 0
    return sum(e.get("n_configs", 0) for e in json.loads(Path(path).read_text()).get("entries", []))


def _clean(o):
    from .history import clean
    return clean(o)


def _finish(res, out_dir, registry_path, n_configs):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    from .history import write_json_atomic
    res = _clean(res)
    write_json_atomic(out_dir / f"report_{res['source']}.json", res)          # latest
    stamp = res["generated"].replace(":", "").replace("-", "")
    arch = out_dir / "runs" / f"{stamp}_{res['source']}.json"                  # every run kept; never overwritten
    if not arch.exists():
        write_json_atomic(arch, res)
    (out_dir / f"report_{res['source']}.md").write_text(markdown(res))
    if registry_path:
        reg = json.loads(Path(registry_path).read_text()) if Path(registry_path).exists() else {"entries": []}
        reg["entries"].append({"run": res["generated"], "label": res["label"], "source": res["source"], "data_hash": res["data_hash"],
                               "code_version": res["code_version"], "n_configs": n_configs, "status": res["status"],
                               "params": {"grid_step": 0.1, "schemes": list(SCHEMES), "shrink_k": SHRINK_K, "holdout_months": 120,
                                          "primary_horizon": 1},
                               "candidate": (res.get("candidate") or {}).get("weights"), "promote": res["decision"]["promote"]})
        reg["total_configurations_examined"] = sum(e["n_configs"] for e in reg["entries"])
        write_json_atomic(Path(registry_path), reg)
    return res


def markdown(r: dict) -> str:
    L = [f"# Factor research report: {r['source']} ({r.get('label') or ''})", "",
         f"Generated {r['generated']} · code {r.get('code_version')} · data {r.get('data_hash')} · status **{r['status']}**", "",
         f"**Decision:** {r['decision']['verdict']}", "", "## Data coverage", "",
         "| Variable | First | Last | Obs | Point-in-time | Investable | Note |", "|---|---|---|---|---|---|---|"]
    for c in r.get("coverage", []):
        L.append(f"| {c['variable']} | {c.get('first', '–')} | {c.get('last', '–')} | {c.get('observations', 0)} | {c['point_in_time']} | "
                 f"{'yes' if c['investable'] else 'no'} | {c.get('note', '')} |")
    if r["status"] != "complete":
        L += ["", f"Reason: {r.get('reason')}"]
    fr = (r.get("factor_report") or {}).get("factors", {})
    if fr:
        L += ["", "## Factor diagnostics (exploration period, 1-month horizon)", "", "| Factor | Months | Mean IC | HAC t | 95% CI | Hit rate | Q5-Q1 /yr | Positive decades |",
              "|---|---|---|---|---|---|---|---|"]
        for k, v in fr.items():
            x = v.get(1) or v.get("1") or {}
            if "mean_ic" in x:
                ci = x.get("ci95") or {}
                L.append(f"| {k} | {x['n']} | {x['mean_ic']:.4f} | {x['t_hac']:.2f} | {_f(ci.get('lo'))} to {_f(ci.get('hi'))} | {x['hit_rate']:.0%} | "
                         f"{_f(x.get('q5_q1_annual'), pct=True)} | {x.get('positive_decades')} |")
    ab = (r.get("factor_report") or {}).get("ablation", {})
    if ab:
        L += ["", "## Ablation (production composite with vs without each factor)", "", "| Factor | IC with | IC without | HAC t | Verdict |", "|---|---|---|---|---|"]
        for k, v in ab.items():
            L.append(f"| {k} | {v['ic_with']:.4f} | {v['ic_without']:.4f} | {_f(v['t_hac'])} | {v['verdict']} |")
    if r.get("holdout"):
        h, c = r["holdout"], r["candidate"]
        L += ["", "## Weights", "", f"Production {r['production_weights']} · candidate {c['weights']} (recency scheme {c['scheme']})",
              f"Bootstrap uncertainty of selected weights: {c['bootstrap_weights']}", "",
              f"## Holdout {r['periods']['holdout'][0]} to {r['periods']['holdout'][1]} (single confirmation run)", "",
              f"IC candidate {_f(h['ic_candidate'].get('mean_ic'))} vs production {_f(h['ic_production'].get('mean_ic'))}; difference HAC t {_f(h['ic_diff_t'])}",
              f"Reality Check p {_f(h['rc_p'])} · SPA p {_f(h['spa_p'])} · PBO {_f(h['pbo'])} · deflated Sharpe {_f(h['dsr'])} · configurations examined (cumulative) {h['n_configs_cumulative']}",
              "", "| Check | Pass |", "|---|---|"] + [f"| {k} | {'yes' if v else 'no'} |" for k, v in r["decision"]["checks"].items()]
    return "\n".join(L) + "\n"


def _f(x, pct=False):
    if x is None:
        return "–"
    return f"{x:+.1%}" if pct else f"{x:.3f}"


# ------------------------------------------------------------------ CLI
def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="Macro Compass factor research (research only; never edits production weights)")
    ap.add_argument("--source", choices=["french", "etf"], default="french")
    ap.add_argument("--cache", type=Path, default=Path("research/cache"))
    ap.add_argument("--out", type=Path, default=Path("docs/research"))
    ap.add_argument("--history-dir", type=Path, default=Path("docs/history"))
    ap.add_argument("--holdout-months", type=int, default=120)
    a = ap.parse_args(argv)
    cov = []
    if a.source == "french":
        ds = rd.french_dataset(a.cache)
        cov.append(rd.coverage("49 industry returns (French)", ds["returns"], "reconstructed index proxy", "yes (CRSP, survivorship-free)", False))
        cov.append(rd.coverage("Industry BE/ME (French)", ds["bm_annual"], "annual accounting", "lagged to July", False))
        cov.append(rd.coverage("FF5 + momentum factors", ds["factors"], "factor returns", "yes", False))
        ds["sector"] = rd.F49_SECTOR
        ds["returns"] = ds["returns"][[c for c in ds["returns"].columns if c in rd.F49_SECTOR]]
    else:
        ds = rd.etf_dataset(a.history_dir)
        if ds is None:
            raise SystemExit("no docs/history/prices_weekly.json")
        cov.append(rd.coverage("24 industry ETFs (repo)", ds["returns"], "investable ETF", "yes (adjusted closes)", True))
    month_ends = ds["returns"].index.to_timestamp(how="end").normalize()
    ind, cpi = rd.alfred_first_release("INDPRO", a.cache), rd.alfred_first_release("CPIAUCSL", a.cache)
    regime = None
    if ind is not None and cpi is not None:
        gy, iy = rd.yoy_as_of(ind, month_ends), rd.yoy_as_of(cpi, month_ends)
        regime = rd.regime_from_yoy(gy, iy)
        regime.index = ds["returns"].index
        cov.append(rd.coverage("INDPRO first releases (ALFRED)", ind.set_index("obs").value, "macro", "yes (first-release dates)", False,
                               f"first publication {ind.published.min().date()}"))
        cov.append(rd.coverage("CPIAUCSL first releases (ALFRED)", cpi.set_index("obs").value, "macro", "yes (first-release dates)", False,
                               f"first publication {cpi.published.min().date()}"))
        cov.append(rd.coverage("Cycle phase (point-in-time proxy)", regime.phase.where(regime.phase.notna()), "derived", "yes", False,
                               "INDPRO YoY vs 10y median + 3m change; CPI YoY 3m change"))
    else:
        cov.append(rd.coverage("Cycle phase", None, "macro", "unavailable", False,
                               "ALFRED needs FRED_API_KEY; revised data is not substituted, so the cycle-fit factor is untested"))
    res = run(ds, regime, a.out, a.holdout_months, label=a.source, registry_path=a.out / "registry.json", coverage=cov)
    log.info("research %s: %s. %s", a.source, res["status"], res["decision"]["verdict"])


if __name__ == "__main__":
    main()
