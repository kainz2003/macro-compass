"""Stage 6 research: macro allocation versus relative opportunity selection (research and paper mode only).

QUESTION. Does it work better to let macro conditions decide WHERE and HOW MUCH to invest (equity exposure, sector
budgets) and let momentum/trend (and value) decide WHICH industries, than to mix the macro regime into the
industry ranking as production does? The answer is not assumed.

PRE-REGISTERED DESIGN (fixed in code before any real-data run of this module; the Phase 5 run showed only that
momentum and trend predict cross-sectional industry returns and that the regime factor hurts the ranking)
  Data          French 49 US industries (reconstructed, survivorship-free, not investable), FF market and T-bill,
                ALFRED first-release INDPRO and CPI (point in time). US only: no conclusion about countries.
  Windows       exploratory   1933 .. 1959   (fixed rules only; learned rules are still in their training period)
                VALIDATION    1960-01 .. 2016-09   walk-forward, out of sample for every learned component;
                              all decisions use this window, also split into 1960-1987 and 1988-2016
                previously examined  2016-10 .. end  (Phase 5 holdout; reported, never optimised on; it can only
                              veto, through a pre-registered sign check)
  Timing        signals use data to month-end t (macro values published by t), trade at the t close, hold month
                t+1; robustness: trade one month later. 10 bp one-way costs; cash earns the T-bill rate. USD.
  Engine A      relative selection. Scores: momentum (0.6 z12-1 + 0.4 z6m), trend (vs 10-month mean), value
                (log BE/ME lagged to July), mom_trend (equal z), mom_trend_value. IC at 1, 3, 6, 12 months,
                overall and sector-neutral. Selection rule (pre-registered): top 25% of industries WITHIN each
                sector by mom_trend (min. one), equal weight. Quality has no long history (stocks only), so it is untested.
  Engine B      macro allocation. Exposure: equity 50% when the US phase is Contraction, else 100% (rest in
                bills). Sector budgets: equal-weight-industry budgets times (1 + 0.5 * production tilt / 2),
                floored at 0, where tilt = PHASE_TILTS + INFLATION_TILT (the production views, unchanged).
                Predictive tests: forward market excess return, volatility and drawdown, and sector-group spreads,
                on phase, quadrant, level (gap), change (chg3), downgrade and phase change; OOS R2 by horizon.
  Hypotheses    H1 Contraction -> lower forward market excess return, higher volatility, deeper drawdowns
                H2 Expansion -> cyclicals beat defensives      H3 Reflation -> industrials+materials+energy lead
                H4 Stagflation -> energy+materials lead        H5 Contraction -> defensives beat cyclicals
                H6 transitions (chg3, downgrade) carry more information than static states (phase, gap)
                H7 the production sector tilts rank sectors' forward returns (sector-level IC > 0)
                H8 momentum works less well in the 3 months after a phase change
  Strategies    production (top quintile of the production composite), momentum-only and mom+trend (top
                quintile), the 2x2x2 factorial {selection} x {exposure} x {sector tilts} at the primary settings
                (includes allocation-only and combined), EW industries, EW sectors, US market.
  Sensitivity   55 overlays on the selection engine: exposure signal {none, contraction, below trend,
                decelerating, downgrade, market trend (price, not macro)} x equity floor {50%, 75%} and sector
                tilts {none, production x0.5 / x1, learned x0.5 / x1} (learned = walk-forward, shrunk phase-
                conditional sector means). White's Reality Check and SPA versus selection-only, PBO, and a
                walk-forward chooser with a one-standard-error preference for the simpler overlay.
  Decision      see decide(). Production weights are never changed by this module.
"""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, scoring, stats
from . import research as rs
from . import research_data as rd

log = logging.getLogger("compass")
HORIZONS = [1, 3, 6, 12]
VALIDATION = ("1960-01", "2016-09")
SUBPERIODS = [("1960-01", "1987-12"), ("1988-01", "2016-09")]
EXPLORATORY = ("1934-01", "1959-12")
PREV_EXAMINED_START = "2016-10"
COST_BPS = config.BACKTEST["cost_bps"]
PRIMARY = {"selection": True, "exposure": ("contraction", 0.5), "tilt": ("theory", 0.5)}
SELECT_SHARE = 0.25            # within each sector; one industry minimum (16 of 48 industries, near a top quintile)
GROUPS = {"cyclical": ["DISC", "INDU", "MATL", "FINL", "TECH"], "defensive": ["STAP", "HLTH", "UTIL"],
          "commodity": ["ENRG", "MATL"], "reflation": ["INDU", "MATL", "ENRG"], "growth": ["TECH", "DISC", "COMM"]}
EXPOSURE_SIGNALS = ["contraction", "below_trend", "decelerating", "downgrade", "market_trend"]
TILTS = [("none", 0), ("theory", 0.5), ("theory", 1.0), ("learned", 0.5), ("learned", 1.0)]
SHRINK = 60
PHASES = ["Recovery", "Expansion", "Slowdown", "Contraction"]
QUADS = ["Goldilocks", "Reflation", "Stagflation", "Disinflationary slowdown"]


# ------------------------------------------------------------------ inputs
def prepare(rets: pd.DataFrame, sector: dict, factors: pd.DataFrame, bm: pd.DataFrame | None, ms: pd.DataFrame) -> dict:
    rets = rets[[c for c in rets.columns if c in sector]]
    ms = ms.reindex(rets.index)
    feats = rs.features(rets, sector, ms[["phase", "infl_dir"]], bm)
    z = {k: rs.zx(feats[k]) for k in feats if k in ("momentum", "trend", "value", "regime")}
    scores = {"momentum": z["momentum"], "trend": z["trend"],
              "mom_trend": rs.composite({"momentum": z["momentum"], "trend": z["trend"]}, {"momentum": .5, "trend": .5})}
    if "value" in z:
        scores["value"] = z["value"]
        scores["mom_trend_value"] = rs.composite({k: z[k] for k in ("momentum", "trend", "value")}, {"momentum": 1 / 3, "trend": 1 / 3, "value": 1 / 3})
    prod = rs.composite({k: z[k] for k in ("regime", "momentum", "trend")}, config.INDUSTRY_WEIGHTS)
    rf = factors["RF"].reindex(rets.index)
    mkt = (factors["Mkt-RF"] + factors["RF"]).reindex(rets.index)
    secs = sorted(set(sector[c] for c in rets.columns))
    return {"rets": rets, "sector": sector, "ms": ms, "scores": scores, "production": prod, "rf": rf, "mkt": mkt,
            "sectors": secs, "alive": rets.notna()}


def window(idx: pd.PeriodIndex, a: str, b: str | None) -> pd.PeriodIndex:
    return idx[(idx >= pd.Period(a, "M")) & ((idx <= pd.Period(b, "M")) if b else True)]


# ------------------------------------------------------------------ engine A: relative selection
def sector_neutral(df: pd.DataFrame, sector: dict) -> pd.DataFrame:
    out = df.copy()
    for s in set(sector.values()):
        cols = [c for c in df.columns if sector.get(c) == s]
        if cols:
            out[cols] = df[cols].sub(df[cols].mean(axis=1), axis=0)
    return out


def engine_a(P: dict, val: pd.PeriodIndex, prev: pd.PeriodIndex) -> dict:
    out, sec = {}, P["sector"]
    labels = {h: rs.fwd_rel(P["rets"], h) for h in HORIZONS}
    for name, sc in P["scores"].items():
        out[name] = {}
        for h in HORIZONS:
            row = {}
            for tag, win in (("validation", val), ("previously_examined", prev)):
                ic = rs.ic_series(sc, labels[h]).reindex(win).dropna()
                icn = rs.ic_series(sector_neutral(sc, sec), sector_neutral(labels[h], sec), min_n=8).reindex(win).dropna()
                row[tag] = _ic(ic, h) | {"sector_neutral_ic": _ic(icn, h).get("mean_ic")}
            out[name][h] = row
    best = {}
    for h in HORIZONS:
        cand = {n: v[h]["validation"] for n, v in out.items() if v[h]["validation"].get("mean_ic") is not None}
        b = max(cand, key=lambda n: cand[n]["mean_ic"]) if cand else None
        best[h] = {"factor": b, "mean_ic": cand[b]["mean_ic"] if b else None, "t_hac": cand[b]["t_hac"] if b else None}
    return {"ic": out, "best_by_horizon": best}


def _ic(ic: pd.Series, h: int) -> dict:
    if len(ic) < stats.MIN_OBS:
        return {"n": len(ic), "mean_ic": None, "note": "insufficient observations"}
    nw = stats.newey_west_t(ic.values, lags=max(h - 1, stats.andrews_lags(ic.values)))
    ci = stats.block_bootstrap_ci(ic.values, overlap=h, reps=500)
    return {"n": len(ic), "mean_ic": nw["mean"], "t_hac": nw["t"], "ci95": [ci["lo"], ci["hi"]], "hit_rate": float((ic > 0).mean())}


# ------------------------------------------------------------------ engine B: macro information
def sector_returns(P: dict) -> pd.DataFrame:
    r, sec = P["rets"], P["sector"]
    return pd.DataFrame({s: r[[c for c in r.columns if sec[c] == s]].mean(axis=1) for s in P["sectors"]})


def fwd_targets(P: dict, h: int) -> dict:
    mkt, rf = P["mkt"], P["rf"]
    lm, lr = np.log1p(mkt), np.log1p(rf)
    fm = sum(lm.shift(-k) for k in range(1, h + 1))
    fr = sum(lr.shift(-k) for k in range(1, h + 1))
    out = {"mkt_excess": np.expm1(fm) - np.expm1(fr)}
    if h >= 3:
        fwd = pd.concat([mkt.shift(-k) for k in range(1, h + 1)], axis=1)
        out["mkt_vol"] = fwd.std(axis=1, ddof=1) * np.sqrt(12)
        cum = (1 + fwd).cumprod(axis=1)
        out["mkt_drawdown"] = (cum / np.maximum(cum.cummax(axis=1), 1.0) - 1).min(axis=1).clip(upper=0)
    S = sector_returns(P)
    ew = P["rets"].mean(axis=1)
    lS = np.log1p(S.sub(0)), np.log1p(ew)
    fS = np.expm1(sum(lS[0].shift(-k) for k in range(1, h + 1)))
    fE = np.expm1(sum(lS[1].shift(-k) for k in range(1, h + 1)))
    rel = fS.sub(fE, axis=0)
    for g, members in GROUPS.items():
        out[f"{g}_rel"] = rel[[m for m in members if m in rel]].mean(axis=1)
    out["cyc_minus_def"] = out["cyclical_rel"] - out["defensive_rel"]
    out["_sector_rel"] = rel
    return out


def states(P: dict) -> pd.DataFrame:
    ms = P["ms"]
    mi = (1 + P["mkt"].fillna(0)).cumprod()
    st = {f"phase={p}": (ms.phase == p).where(ms.phase.notna()) for p in PHASES}
    st |= {f"quadrant={q}": (ms.quadrant == q).where(ms.quadrant.notna()) for q in QUADS}
    st["below_trend"] = (ms.gap < 0).where(ms.gap.notna())
    st["decelerating"] = (ms.chg3 < 0).where(ms.chg3.notna())
    st["downgrade"] = ms.downgrade
    st["phase_changed_3m"] = ms.changed
    st["market_below_10m_avg"] = (mi < mi.rolling(10).mean()).where(mi.rolling(10).mean().notna())
    return pd.DataFrame(st).astype(float)


HYPOTHESES = [
    ("H1a", "phase=Contraction", "mkt_excess", -1, "Contraction: lower forward market excess return"),
    ("H1b", "phase=Contraction", "mkt_vol", +1, "Contraction: higher forward volatility"),
    ("H1c", "phase=Contraction", "mkt_drawdown", -1, "Contraction: deeper forward drawdown"),
    ("H2", "phase=Expansion", "cyc_minus_def", +1, "Expansion: cyclicals beat defensives"),
    ("H3", "quadrant=Reflation", "reflation_rel", +1, "Reflation: industrials, materials and energy lead"),
    ("H4", "quadrant=Stagflation", "commodity_rel", +1, "Stagflation: energy and materials lead"),
    ("H5", "phase=Contraction", "cyc_minus_def", -1, "Contraction: defensives beat cyclicals"),
]


def engine_b(P: dict, val: pd.PeriodIndex, prev: pd.PeriodIndex) -> dict:
    S = states(P)
    res = {"conditional": {}, "hypotheses": [], "oos_r2": {}, "sector_tilt_ic": {}, "momentum_after_change": None}
    T = {h: fwd_targets(P, h) for h in HORIZONS}
    for h in HORIZONS:
        res["conditional"][h] = {}
        for tgt, y in T[h].items():
            if tgt.startswith("_"):
                continue
            rows = {}
            for s in S.columns:
                rows[s] = _cond(y, S[s], val, h)
            res["conditional"][h][tgt] = rows
    for hid, s, tgt, sign, text in HYPOTHESES:
        per_h = {}
        for h in HORIZONS:
            if tgt not in T[h]:
                continue
            c = {tag: _cond(T[h][tgt], S[s], win, h) for tag, win in
                 (("validation", val), ("1960-1987", window(val, *SUBPERIODS[0])), ("1988-2016", window(val, *SUBPERIODS[1])),
                  ("previously_examined", prev))}
            v = c["validation"]
            c["supported"] = bool(v.get("t") is not None and v["t"] * sign > 2 and all(
                (c[p].get("diff") or 0) * sign > 0 for p in ("1960-1987", "1988-2016")))
            per_h[h] = c
        res["hypotheses"].append({"id": hid, "state": s, "target": tgt, "expected_sign": sign, "text": text, "by_horizon": per_h,
                                  "supported_horizons": [h for h, c in per_h.items() if c["supported"]]})
    # H6: out-of-sample forecasts of the market from each state variable (walk-forward conditional means)
    for h in HORIZONS:
        res["oos_r2"][h] = {}
        for tgt in ("mkt_excess", "mkt_vol"):
            if tgt not in T[h]:
                continue
            res["oos_r2"][h][tgt] = {k: oos_r2(T[h][tgt], key, val, h) for k, key in _state_keys(P).items()}
    # H7: do the production sector tilts rank forward sector returns?
    tilt = _theory_tilts(P)
    for h in HORIZONS:
        ic = rs.ic_series(tilt, T[h]["_sector_rel"], min_n=8)
        res["sector_tilt_ic"][h] = {"validation": _ic(ic.reindex(val).dropna(), h), "previously_examined": _ic(ic.reindex(prev).dropna(), h),
                                    "by_phase": {p: _ic(ic.reindex(val)[(P["ms"].phase.reindex(val) == p).values].dropna(), h).get("mean_ic") for p in PHASES}}
    # H8: momentum IC after a phase change
    ic = rs.ic_series(P["scores"]["momentum"], rs.fwd_rel(P["rets"], 1)).reindex(val)
    ch = P["ms"].changed.reindex(val)
    a, b = ic[ch == True].dropna(), ic[ch == False].dropna()  # noqa: E712
    d = stats.ols_hac(ic.values, (ch == True).astype(float).where(ch.notna()).values)  # noqa: E712
    res["momentum_after_change"] = {"ic_after_change": float(a.mean()) if len(a) else None, "n_after": len(a),
                                    "ic_otherwise": float(b.mean()) if len(b) else None, "n_otherwise": len(b),
                                    "diff_t_hac": d["t"][1] if d else None}
    return res


def _cond(y: pd.Series, s: pd.Series, win: pd.PeriodIndex, h: int) -> dict:
    y, s = y.reindex(win), s.reindex(win)
    r = stats.ols_hac(y.values, s.values, lags=max(h - 1, 1) + 2)
    if r is None or s.dropna().nunique() < 2:
        return {"n": int(s.notna().sum())}
    in_s = int((s == 1).sum())
    return {"diff": r["coef"][1], "t": r["t"][1], "mean_in_state": float(y[s == 1].mean()), "mean_otherwise": float(y[s == 0].mean()),
            "months_in_state": in_s, "n": r["n"]}


def _state_keys(P: dict) -> dict:
    ms = P["ms"]
    return {"phase (static)": ms.phase, "quadrant (static)": ms.quadrant, "below trend (level)": (ms.gap < 0).where(ms.gap.notna()),
            "decelerating (change)": (ms.chg3 < 0).where(ms.chg3.notna()), "downgrade (transition)": ms.downgrade}


def oos_r2(y: pd.Series, key: pd.Series, val: pd.PeriodIndex, h: int, min_train: int = 120) -> dict:
    """Expanding-window forecast = training mean of y in the current state (shrunk to the overall mean, k=SHRINK),
    against the expanding overall mean. Training uses labels fully observed before t (purge h)."""
    idx = y.index
    pos = {p: i for i, p in enumerate(idx)}
    k = key.reindex(idx)
    codes = pd.Series(pd.Categorical(k.where(k.notna(), None).astype(object)).codes, index=idx).astype(float).where(k.notna()).values
    yv = y.values
    e_m, e_s = [], []
    for t in val:
        i = pos.get(t)
        if i is None or np.isnan(yv[i]) or np.isnan(codes[i]):
            continue
        n_tr = max(0, i - h + 1)
        ty, tk = yv[:n_tr], codes[:n_tr]
        ok = ~np.isnan(ty) & ~np.isnan(tk)
        if ok.sum() < min_train:
            continue
        m = ty[ok].mean()
        sel = ok & (tk == codes[i])
        n = sel.sum()
        f = (n * ty[sel].mean() + SHRINK * m) / (n + SHRINK) if n else m
        e_m.append((yv[i] - m) ** 2)
        e_s.append((yv[i] - f) ** 2)
    if len(e_m) < stats.MIN_OBS:
        return {"n": len(e_m), "r2": None}
    e_m, e_s = np.array(e_m), np.array(e_s)
    dm = stats.newey_west_t(e_m - e_s, lags=max(h - 1, 1) + 2)
    return {"r2_oos": float(1 - e_s.sum() / e_m.sum()), "dm_t": dm["t"], "n": len(e_m)}


def _na(v):
    return v is None or (isinstance(v, float) and np.isnan(v))


def _theory_tilts(P: dict) -> pd.DataFrame:
    ms = P["ms"]
    rows = {}
    for t in P["rets"].index:
        p, i = ms.phase.get(t), ms.infl_dir.get(t)
        if _na(p):
            continue
        tl = scoring.sector_tilts(p, 0 if _na(i) else int(i))
        rows[t] = {s: tl.get(s, 0.0) for s in P["sectors"]}
    return pd.DataFrame.from_dict(rows, orient="index").reindex(P["rets"].index)


def _learned_tilts(P: dict, min_train: int = 120) -> pd.DataFrame:
    """Walk-forward phase-conditional sector tilts, refit each January on labels observed before the refit month.
    tilt = shrunk mean 1-month forward sector return relative to EW industries, scaled by its cross-sector spread."""
    rel = fwd_targets(P, 1)["_sector_rel"]
    ph = P["ms"].phase
    idx = P["rets"].index
    out = pd.DataFrame(np.nan, index=idx, columns=P["sectors"])
    cur = None
    for i, t in enumerate(idx):
        if cur is None or t.month == 1:
            cut = i - 1                                    # label of month j uses return j+1 <= t-1 -> j <= i-2
            tr = rel.iloc[:max(0, cut)]
            tp = ph.iloc[:max(0, cut)]
            ok = tr.notna().all(axis=1) & tp.notna()
            if ok.sum() >= min_train:
                cur = {}
                for p in PHASES:
                    sub = tr[ok & (tp == p)]
                    n = len(sub)
                    mu = sub.mean() * n / (n + SHRINK) if n else pd.Series(0.0, index=tr.columns)
                    sd = mu.std(ddof=0)
                    cur[p] = (mu / sd).clip(-2, 2) if sd > 0 else mu * 0
            else:
                cur = None
        p = ph.iloc[i]
        if cur is not None and not _na(p):
            out.iloc[i] = cur[p].reindex(P["sectors"]).fillna(0).values
    return out


# ------------------------------------------------------------------ portfolio construction (targets at month end t)
def exposure(P: dict, signal: str | None, floor: float) -> pd.Series:
    idx = P["rets"].index
    if not signal or signal == "none":
        return pd.Series(1.0, index=idx)
    S = states(P)
    col = {"contraction": "phase=Contraction", "below_trend": "below_trend", "decelerating": "decelerating",
           "downgrade": "downgrade", "market_trend": "market_below_10m_avg"}[signal]
    return pd.Series(np.where(S[col] == 1, floor, 1.0), index=idx)


def tilt_multipliers(P: dict, kind: str, kappa: float, cache: dict) -> pd.DataFrame:
    if kind == "none" or not kappa:
        return pd.DataFrame(1.0, index=P["rets"].index, columns=P["sectors"])
    if kind not in cache:
        cache[kind] = _theory_tilts(P) if kind == "theory" else _learned_tilts(P)
    return (1 + kappa * cache[kind] / 2).clip(lower=0).fillna(1.0)


def targets(P: dict, selection: bool, expo: pd.Series, mult: pd.DataFrame, score: pd.DataFrame | None = None) -> pd.DataFrame:
    """Risky weights per industry at month end t: macro sector budgets (EW-industry budgets x multipliers), filled
    either with every available industry (no selection) or the top 25% within the sector by score."""
    score = P["scores"]["mom_trend"] if score is None else score
    avail = P["alive"] & score.notna()
    W = pd.DataFrame(0.0, index=avail.index, columns=avail.columns)
    budgets, members = {}, {}
    for s in P["sectors"]:
        cols = [c for c in avail.columns if P["sector"][c] == s]
        a = avail[cols]
        n = a.sum(axis=1)
        if selection:
            rk = score[cols].where(a).rank(axis=1, ascending=False, method="first")
            k = np.ceil(SELECT_SHARE * n).clip(lower=1)
            m = rk.le(k, axis=0) & a
        else:
            m = a
        members[s] = (cols, m)
        budgets[s] = n * mult[s]
    tot = sum(budgets.values()).replace(0, np.nan)
    for s, (cols, m) in members.items():
        cnt = m.sum(axis=1).replace(0, np.nan)
        W[cols] = m.astype(float).mul((budgets[s] / tot / cnt).fillna(0), axis=0)
    W = W.mul(expo, axis=0)
    return W.mul(avail.any(axis=1).astype(float), axis=0)


def top_quintile(P: dict, score: pd.DataFrame) -> pd.DataFrame:
    avail = P["alive"] & score.notna()
    sc = score.where(avail)
    m = sc.ge(sc.quantile(0.8, axis=1), axis=0) & avail
    return m.astype(float).div(m.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)


# ------------------------------------------------------------------ monthly execution (identical to backtest.simulate, see tests)
def execute(W: pd.DataFrame, P: dict, lag: int = 0, cost_bps: float = COST_BPS) -> pd.DataFrame:
    """W formed at the end of month t is held over month t+1 (lag=1: over t+2). Costs on one-way turnover against
    the drifted book; cash earns the T-bill rate."""
    R = P["rets"].fillna(0.0)
    Wa = W.shift(1 + lag).fillna(0.0)
    rf = P["rf"].fillna(0.0)
    cash = 1 - Wa.sum(axis=1)
    gross = (Wa * R).sum(axis=1) + cash * rf
    drift = Wa.mul(1 + R).div(1 + gross, axis=0)
    prev = drift.shift(1).fillna(0.0)
    held = Wa.sum(axis=1) > 0
    turn = (Wa - prev).abs().sum(axis=1).where(held | (prev.sum(axis=1) > 0), 0.0)
    cost = turn * cost_bps / 1e4
    net = (1 - cost) * (1 + gross) - 1
    return pd.DataFrame({"gross": gross, "net": net, "turnover": turn, "cost": cost, "exposure": Wa.sum(axis=1), "rf": rf, "held": held})


def metrics(x: pd.DataFrame, win: pd.PeriodIndex, mkt: pd.Series | None = None) -> dict:
    d = x.reindex(win)
    d = d[d.held]
    if len(d) < stats.MIN_OBS:
        return {"months": len(d), "note": "insufficient"}
    r, ex = d.net, d.net - d.rf
    nav = (1 + r).cumprod()
    yrs = len(r) / 12
    dn = ex[ex < 0]
    out = {"months": len(d), "cagr": float(nav.iloc[-1] ** (1 / yrs) - 1), "vol": float(r.std(ddof=1) * np.sqrt(12)),
           "sharpe": stats.sharpe(ex.values), "sortino": float(ex.mean() * 12 / (np.sqrt((dn ** 2).sum() / len(ex)) * np.sqrt(12))) if len(dn) else None,
           "max_drawdown": float((nav / nav.cummax() - 1).min()), "worst_12m": float(((1 + r).rolling(12).apply(np.prod, raw=True) - 1).min()),
           "turnover_annual": float(d.turnover.mean() * 12), "cost_annual": float(d.cost.mean() * 12), "avg_exposure": float(d.exposure.mean())}
    if mkt is not None:
        m = (mkt.reindex(d.index) - d.rf)
        out["beta"] = float(np.cov(ex, m)[0, 1] / m.var()) if m.var() > 0 else None
        down = m < 0
        out["downside_capture"] = float(ex[down].mean() / m[down].mean()) if down.any() else None
    return out


# ------------------------------------------------------------------ attribution (exact, arithmetic, monthly)
def attribution(W: pd.DataFrame, Wb: pd.DataFrame, P: dict, run: pd.DataFrame) -> pd.DataFrame:
    """Active net return vs the gross EW-industry benchmark = cash/exposure + e*(allocation + selection + interaction)
    + costs, using the weights actually held each month (Brinson-Fachler at sector level). Sums exactly."""
    R = P["rets"].fillna(0.0)
    Wa, Ba = W.shift(1).fillna(0.0), Wb.shift(1).fillna(0.0)
    e = Wa.sum(axis=1)
    ws = Wa.div(e.replace(0, np.nan), axis=0).fillna(0.0)
    bs = Ba.div(Ba.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    RB = (bs * R).sum(axis=1)
    rows = {"allocation": 0.0, "selection": 0.0, "interaction": 0.0}
    by_sector = {}
    for s in P["sectors"]:
        cols = [c for c in R.columns if P["sector"][c] == s]
        Ws, Bs = ws[cols].sum(axis=1), bs[cols].sum(axis=1)
        RPs = (ws[cols] * R[cols]).sum(axis=1) / Ws.replace(0, np.nan)
        RBs = (bs[cols] * R[cols]).sum(axis=1) / Bs.replace(0, np.nan)
        RPs = RPs.fillna(RBs).fillna(0.0)
        RBs = RBs.fillna(0.0)
        a = (Ws - Bs) * (RBs - RB)
        sl = Bs * (RPs - RBs)
        it = (Ws - Bs) * (RPs - RBs)
        by_sector[s] = pd.DataFrame({"allocation": a * e, "selection": sl * e, "interaction": it * e})
        rows["allocation"] = rows["allocation"] + a
        rows["selection"] = rows["selection"] + sl
        rows["interaction"] = rows["interaction"] + it
    out = pd.DataFrame({"cash_and_exposure": (1 - e) * (run.rf - RB), "allocation": e * rows["allocation"],
                        "selection": e * rows["selection"], "interaction": e * rows["interaction"], "costs": run.net - run.gross})
    out["active_total"] = run.net - RB
    out["check"] = out["active_total"] - out[["cash_and_exposure", "allocation", "selection", "interaction", "costs"]].sum(axis=1)
    out.attrs["by_sector"] = by_sector
    return out


def summarise_attr(A: pd.DataFrame, win: pd.PeriodIndex, ph: pd.Series) -> dict:
    a = A.reindex(win).dropna(how="all")
    comp = ["cash_and_exposure", "allocation", "selection", "interaction", "costs", "active_total"]
    tot = {c: {"annual": float(a[c].mean() * 12), "t_hac": stats.newey_west_t(a[c].values)["t"]} for c in comp}
    form = ph.shift(1).reindex(a.index)                 # regime at formation
    by_phase = {p: {c: float(a[c][form == p].mean() * 12) for c in comp} | {"months": int((form == p).sum())} for p in PHASES}
    by_sector = {s: {k: float(v[k].reindex(win).mean() * 12) for k in ("allocation", "selection", "interaction")}
                 for s, v in A.attrs.get("by_sector", {}).items()}
    return {"total": tot, "by_phase": by_phase, "by_sector": by_sector, "max_abs_residual": float(a["check"].abs().max())}


# ------------------------------------------------------------------ run
def strategies(P: dict) -> dict:
    cache = {}
    one = pd.Series(1.0, index=P["rets"].index)
    flat = tilt_multipliers(P, "none", 0, cache)
    ex = exposure(P, *PRIMARY["exposure"])
    th = tilt_multipliers(P, *PRIMARY["tilt"], cache)
    S = {"production": top_quintile(P, P["production"]), "momentum_only": top_quintile(P, P["scores"]["momentum"]),
         "mom_trend_top_quintile": top_quintile(P, P["scores"]["mom_trend"])}
    for sel in (False, True):
        for e_on in (False, True):
            for t_on in (False, True):
                S[_cell(sel, e_on, t_on)] = targets(P, sel, ex if e_on else one, th if t_on else flat)
    tq = S["mom_trend_top_quintile"]
    m_ind = th[[P["sector"][c] for c in tq.columns]]
    m_ind.columns = tq.columns
    rw = tq * m_ind
    S["combined_unconstrained"] = rw.div(rw.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0).mul(ex, axis=0)
    secs = P["sectors"]
    S["ew_sectors"] = targets(P, False, one, pd.DataFrame({s: 1.0 for s in secs}, index=P["rets"].index).div(
        pd.DataFrame({s: P["alive"][[c for c in P["rets"].columns if P["sector"][c] == s]].sum(axis=1) for s in secs}).replace(0, np.nan)).fillna(0))
    return S, cache


def _cell(sel, e_on, t_on):
    names = {(0, 0, 0): "ew_industries", (1, 0, 0): "selection_only", (0, 1, 0): "exposure_only", (0, 0, 1): "tilts_only",
             (0, 1, 1): "allocation_only", (1, 1, 0): "selection_exposure", (1, 0, 1): "selection_tilts", (1, 1, 1): "combined"}
    return names[(int(sel), int(e_on), int(t_on))]


def grid(P: dict, cache: dict) -> dict:
    out = {}
    exps = [("none", 1.0)] + [(s, f) for s in EXPOSURE_SIGNALS for f in (0.5, 0.75)]
    for es, fl in exps:
        ex = exposure(P, es, fl)
        for kind, k in TILTS:
            out[f"{es}@{fl:g}|{kind}x{k:g}"] = targets(P, True, ex, tilt_multipliers(P, kind, k, cache))
    return out


def complexity(name: str) -> int:
    e, t = name.split("|")
    return int(not e.startswith("none")) + int(not t.startswith("none")) + int("learned" in t)


def walk_forward_choice(runs: dict, val: pd.PeriodIndex, min_train: int = 120) -> dict:
    """Each January choose the overlay with the best expanding-window Sharpe (net, excess); among overlays within one
    standard error of the best, the simplest (fewest components). Training ends the month before."""
    names = list(runs)
    ex = pd.DataFrame({n: (runs[n].net - runs[n].rf).where(runs[n].held) for n in names})
    first = ex.dropna(how="all").index[0]
    rows, picks, cur = [], [], None
    for t in val:
        if cur is None or t.month == 1:
            tr = ex.loc[first:t - 1].dropna()
            if len(tr) >= min_train:
                sr = tr.mean() / tr.std(ddof=1) * np.sqrt(12)
                se = np.sqrt((1 + 0.5 * (sr / np.sqrt(12)) ** 2) / len(tr)) * np.sqrt(12)
                best = sr.idxmax()
                near = [n for n in names if sr[n] >= sr[best] - se[best]]
                cur = min(near, key=lambda n: (complexity(n), -sr[n]))
                picks.append({"from": str(t), "overlay": cur})
        if cur is not None and t in ex.index:
            rows.append((t, ex.at[t, cur] + runs[cur].rf.get(t, 0), runs[cur].rf.get(t, 0), runs[cur].turnover.get(t, 0), runs[cur].cost.get(t, 0), runs[cur].exposure.get(t, 0)))
    df = pd.DataFrame(rows, columns=["t", "net", "rf", "turnover", "cost", "exposure"]).set_index("t")
    df["gross"], df["held"] = df.net, True
    return {"run": df, "picks": picks}


def run(rets, sector, factors, bm, ms, out_dir: Path | None = None, source: str = "french", data_hash: str | None = None,
        registry_path: Path | None = None, coverage: list | None = None, etf: dict | None = None) -> dict:
    P = prepare(rets, sector, factors, bm, ms)
    idx = P["rets"].index
    val = window(idx, *VALIDATION)
    prev = window(idx, PREV_EXAMINED_START, None)
    res = {"stage": "separation", "source": source, "data_hash": data_hash, "code_version": rs._code_version(),
           "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "design": __doc__.split("PRE-REGISTERED DESIGN")[1].split("Decision")[0].strip(),
           "primary": {"selection": f"top {SELECT_SHARE:.0%} within sector by mom_trend", "exposure": PRIMARY["exposure"], "tilt": PRIMARY["tilt"]},
           "windows": {"validation": [str(val[0]), str(val[-1])] if len(val) else None, "subperiods": SUBPERIODS, "exploratory": EXPLORATORY,
                       "previously_examined": [str(prev[0]), str(prev[-1])] if len(prev) else None},
           "coverage": coverage or [], "production_weights": config.INDUSTRY_WEIGHTS}
    if len(val) < 240 or P["ms"].phase.reindex(val).notna().mean() < 0.8:
        res |= {"status": "insufficient", "reason": f"{len(val)} validation months with macro data",
                "decision": {"recommendation": "inconclusive", "verdict": "Inconclusive: not enough history. Production model retained."}}
        return _finish(res, out_dir, registry_path, 0)
    log.info("engine A (selection)")
    res["engine_a"] = engine_a(P, val, prev)
    log.info("engine B (macro)")
    res["engine_b"] = engine_b(P, val, prev)
    log.info("strategies")
    S, cache = strategies(P)
    runs = {k: execute(W, P) for k, W in S.items()}
    runs["us_market"] = pd.DataFrame({"gross": P["mkt"], "net": P["mkt"], "turnover": 0.0, "cost": 0.0, "exposure": 1.0, "rf": P["rf"],
                                      "held": P["mkt"].notna()})
    wins = {"validation": val, "1960-1987": window(val, *SUBPERIODS[0]), "1988-2016": window(val, *SUBPERIODS[1]),
            "exploratory": window(idx, *EXPLORATORY), "previously_examined": prev}
    res["performance"] = {k: {w: metrics(r, wv, P["mkt"]) for w, wv in wins.items()} for k, r in runs.items()}
    res["performance_trade_next_month"] = {k: metrics(execute(S[k], P, lag=1), val, P["mkt"]) for k in
                                           ("production", "momentum_only", "mom_trend_top_quintile", "selection_only", "allocation_only", "combined", "combined_unconstrained")}
    ex = {k: (r.net - r.rf).where(r.held) for k, r in runs.items()}
    comps = {"combined vs selection_only": ("combined", "selection_only"), "combined vs allocation_only": ("combined", "allocation_only"),
             "combined vs production": ("combined", "production"), "selection_only vs production": ("selection_only", "production"),
             "selection_only vs ew_industries": ("selection_only", "ew_industries"), "allocation_only vs ew_industries": ("allocation_only", "ew_industries"),
             "mom_trend_top_quintile vs production": ("mom_trend_top_quintile", "production"),
             "selection_exposure vs selection_only": ("selection_exposure", "selection_only"),
             "combined_unconstrained vs mom_trend_top_quintile": ("combined_unconstrained", "mom_trend_top_quintile"),
             "combined_unconstrained vs production": ("combined_unconstrained", "production"),
             "selection_tilts vs selection_only": ("selection_tilts", "selection_only")}
    res["comparisons"] = {name: {w: _cmp(ex[a], ex[b], wv) for w, wv in wins.items() if w != "exploratory"} for name, (a, b) in comps.items()}
    # factorial decomposition of Sharpe (validation): main effects and interaction of the two engines
    sh = {k: res["performance"][k]["validation"].get("sharpe") for k in ("ew_industries", "selection_only", "allocation_only", "combined")}
    if all(v is not None for v in sh.values()):
        res["factorial_sharpe"] = sh | {"selection_effect_alone": sh["selection_only"] - sh["ew_industries"],
                                        "allocation_effect_alone": sh["allocation_only"] - sh["ew_industries"],
                                        "macro_increment_given_selection": sh["combined"] - sh["selection_only"],
                                        "selection_increment_given_macro": sh["combined"] - sh["allocation_only"],
                                        "interaction": sh["combined"] - sh["selection_only"] - sh["allocation_only"] + sh["ew_industries"]}
    ph = P["ms"].phase
    res["by_regime"] = {k: _by_regime(ex[k], ph, val) for k in ("production", "momentum_only", "mom_trend_top_quintile", "selection_only", "allocation_only", "combined", "combined_unconstrained", "ew_industries", "us_market")}
    res["attribution"] = {k: summarise_attr(attribution(S[k], S["ew_industries"], P, runs[k]), val, ph)
                          for k in ("selection_only", "allocation_only", "combined", "production")}
    # fidelity: the vectorised executor must equal backtest.simulate on the production strategy
    res["engine_check"] = _check_against_simulate(S["production"], P, runs["production"])
    log.info("sensitivity grid")
    G = grid(P, cache)
    gr = {k: execute(W, P) for k, W in G.items()}
    gex = pd.DataFrame({k: (r.net - r.rf).where(r.held) for k, r in gr.items()}).reindex(val).dropna()
    base = "none@1|nonex0"
    diff = gex.drop(columns=[base]).sub(gex[base], axis=0)
    rc = stats.spa_test(diff.to_numpy(), reps=1000)
    pbo = stats.pbo_cscv(gex.to_numpy(), n_splits=16)
    srs = gex.mean() / gex.std(ddof=1) * np.sqrt(12)
    best = srs.idxmax()
    wf = walk_forward_choice(gr, val)
    wfm = metrics(wf["run"], val, P["mkt"])
    res["sensitivity"] = {"n_overlays": len(G), "sharpe": srs.round(4).to_dict(), "best": best, "best_sharpe": float(srs[best]),
                          "selection_only_sharpe": float(srs[base]), "reality_check_p": rc.get("rc_p"), "spa_p": rc.get("spa_p"),
                          "pbo": pbo.get("pbo"), "walk_forward": {"metrics": wfm, "picks": wf["picks"],
                                                                  "vs_selection_only": _cmp(wf["run"].net - wf["run"].rf, ex["selection_only"], val)},
                          "dsr_primary": stats.deflated_sharpe(float(ex["combined"].reindex(val).mean() / ex["combined"].reindex(val).std(ddof=1)),
                                                               len(val), len(G) + len(S), float(np.var(srs / np.sqrt(12))),
                                                               float(ex["combined"].reindex(val).skew()), float(ex["combined"].reindex(val).kurt() + 3))}
    if etf is not None:
        res["investable_check"] = investable_check(etf)
    res["decision"] = decide(res)
    res["status"] = "complete"
    return _finish(res, out_dir, registry_path, len(G) + len(S) + 5 * len(HORIZONS))


def _cmp(a: pd.Series, b: pd.Series, win: pd.PeriodIndex) -> dict:
    a, b = a.reindex(win), b.reindex(win)
    ok = a.notna() & b.notna()
    d = (a - b)[ok]
    if ok.sum() < stats.MIN_OBS:
        return {"n": int(ok.sum())}
    nw = stats.newey_west_t(d.values)
    ci = stats.sharpe_diff_ci(a[ok].values, b[ok].values)
    return {"n": int(ok.sum()), "excess_return_diff_annual": nw["mean"] * 12, "t_hac": nw["t"], "sharpe_diff": ci["estimate"],
            "sharpe_diff_ci95": [ci["lo"], ci["hi"]]}


def _by_regime(ex: pd.Series, ph: pd.Series, win: pd.PeriodIndex) -> dict:
    form = ph.shift(1).reindex(win)
    e = ex.reindex(win)
    out = {}
    for p in PHASES:
        x = e[form == p].dropna()
        out[p] = {"months": len(x), "excess_annual": float(x.mean() * 12) if len(x) else None,
                  "sharpe": stats.sharpe(x.values) if len(x) >= stats.MIN_OBS else None}
    return out


def _check_against_simulate(W: pd.DataFrame, P: dict, run_: pd.DataFrame) -> dict:
    from . import backtest
    px = (1 + P["rets"].fillna(0)).cumprod()
    ts = px.index.to_timestamp(how="end").normalize()
    px.index = ts
    rf = pd.Series(P["rf"].fillna(0).values, index=ts)
    seg = W.index[-120:]
    tg = [(t.to_timestamp(how="end").normalize() - pd.Timedelta(days=1), {c: v for c, v in W.loc[t].items() if v > 0}, {}) for t in seg[:-1]]
    sim = backtest.simulate(px, tg, rf, cost_bps=COST_BPS, band=0.0, lag=1)
    sr = np.array([p["ret"] for p in sim["periods"] if not p.get("open")])[1:]   # period return net of its entry cost;
    mine = run_.net.reindex(seg[2:]).values                # skip the first period: simulate starts from an empty book
    n = min(len(sr), len(mine))
    gap = float(np.max(np.abs(sr[:n] - mine[:n]))) if n else None
    return {"months_compared": n, "max_abs_monthly_difference": gap, "identical": gap is not None and gap < 2e-6}


def investable_check(etf: dict) -> dict:
    """Frozen primary rules on the repo's investable ETF panel. Short sample: descriptive only, no inference."""
    try:
        P = prepare(etf["returns"], etf["sector"], etf["factors"], None, etf["ms"])
        S, _ = strategies(P)
        idx = P["rets"].index
        win = idx[P["scores"]["mom_trend"].notna().sum(axis=1) >= 8]
        out = {k: metrics(execute(S[k], P), win[1:]) for k in ("production", "momentum_only", "selection_only", "allocation_only", "combined", "ew_industries")}
        for b, s in (etf.get("benchmarks") or {}).items():
            out[b] = metrics(pd.DataFrame({"gross": s, "net": s, "turnover": 0.0, "cost": 0.0, "exposure": 1.0, "rf": P["rf"], "held": s.notna()}), win[1:])
        return {"window": [str(win[1]), str(win[-1])] if len(win) > 1 else None, "metrics": out,
                "note": "Investable ETF closes, US-listed. Under five years: descriptive only, no significance claimed."}
    except Exception as e:  # noqa: BLE001
        return {"note": f"investable check unavailable: {e}"}


# ------------------------------------------------------------------ decision (pre-registered)
def decide(r: dict) -> dict:
    c = r["comparisons"]
    perf = r["performance"]

    def ci_pos(name, w="validation"):
        x = c[name].get(w, {}).get("sharpe_diff_ci95") or [None, None]
        return x[0] is not None and x[0] > 0

    def sub_pos(name):
        return all((c[name].get(w, {}).get("sharpe_diff") or 0) > 0 for w in ("1960-1987", "1988-2016"))

    def not_contradicted(name):
        return (c[name].get("previously_examined", {}).get("sharpe_diff") or 0) >= 0

    cv, sv = perf["combined"]["validation"], perf["selection_only"]["validation"]
    macro_adds = ci_pos("combined vs selection_only") and sub_pos("combined vs selection_only") and cv["max_drawdown"] >= sv["max_drawdown"]
    risk_only = (not macro_adds and cv["vol"] <= 0.9 * sv["vol"] and cv["max_drawdown"] >= 0.9 * sv["max_drawdown"]
                 and (c["combined vs selection_only"]["validation"].get("sharpe_diff") or -1) >= -0.05)
    sel_beats_prod = ci_pos("selection_only vs production") and sub_pos("selection_only vs production")
    comb_beats_prod = ci_pos("combined vs production") and sub_pos("combined vs production")
    rcp = r["sensitivity"].get("reality_check_p")
    grid_supported = rcp is not None and rcp < 0.05                  # a bootstrap p of exactly 0 is significant, not missing
    checks = {
        "macro overlay improves the selection engine (Sharpe CI > 0, both subperiods, drawdown not worse)": macro_adds,
        "macro overlay at least reduces risk (vol and drawdown >= 10% lower, Sharpe within 0.05)": macro_adds or risk_only,
        "selection-only beats production (Sharpe CI > 0, both subperiods)": sel_beats_prod,
        "combined beats production (Sharpe CI > 0, both subperiods)": comb_beats_prod,
        "combined not contradicted by the previously examined 2016-2026 period": not_contradicted("combined vs production"),
        "some sensitivity overlay beats selection-only after data snooping (Reality Check p < 0.05)": grid_supported,
    }
    if macro_adds and comb_beats_prod and checks["combined not contradicted by the previously examined 2016-2026 period"]:
        rec, txt = "separate", "Separate the engines: macro allocation (exposure and sector budgets) plus within-sector relative selection."
    elif (risk_only or macro_adds) and sel_beats_prod and not_contradicted("selection_only vs production"):
        rec, txt = "selection_with_risk_overlay", "Relative selection for industries; macro used only to cut equity exposure (risk control)."
    elif sel_beats_prod and not_contradicted("selection_only vs production"):
        rec, txt = "selection_only", "Relative selection without macro inputs; macro conditions shown as context, not used for weights."
    else:
        rec, txt = "inconclusive", "Inconclusive: retain the production model."
    return {"recommendation": rec, "verdict": txt + " Research and paper-trading mode only; production weights unchanged.",
            "checks": checks}


# ------------------------------------------------------------------ outputs
def _finish(res: dict, out_dir: Path | None, registry_path: Path | None, n_configs: int) -> dict:
    from .history import clean, write_json_atomic
    res = clean(res)
    if out_dir is None:
        return res
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = f"separation_{res['source']}"
    write_json_atomic(out_dir / f"report_{tag}.json", res)
    (out_dir / f"report_{tag}.md").write_text(markdown(res))
    stamp = res["generated"].replace(":", "").replace("-", "")
    arch = out_dir / "runs" / f"{stamp}_{tag}.json"
    if not arch.exists():
        write_json_atomic(arch, res)
    if registry_path:
        reg = json.loads(Path(registry_path).read_text()) if Path(registry_path).exists() else {"entries": []}
        reg["entries"].append({"run": res["generated"], "label": "separation", "stage": "separation", "source": res["source"],
                               "data_hash": res["data_hash"], "code_version": res["code_version"], "n_configs": n_configs,
                               "status": res["status"], "params": {"primary": res.get("primary"), "grid": "6 exposure x 2 floors x 5 tilts",
                                                                   "validation": VALIDATION},
                               "candidate": None, "promote": False, "recommendation": res["decision"]["recommendation"]})
        reg["total_configurations_examined"] = sum(e.get("n_configs", 0) for e in reg["entries"])
        write_json_atomic(Path(registry_path), reg)
    return res


def _p(x, pct=True, dp=1):
    if x is None:
        return "–"
    return f"{x * 100:+.{dp}f}%" if pct else f"{x:.{dp}f}"


def markdown(r: dict) -> str:
    L = [f"# Macro allocation vs relative selection ({r['source']})", "",
         f"Generated {r['generated']} · code {r.get('code_version')} · data {r.get('data_hash')} · status **{r['status']}**", "",
         f"**Recommendation:** {r['decision']['verdict']}", ""]
    if r["status"] != "complete":
        return "\n".join(L + [f"Reason: {r.get('reason')}"]) + "\n"
    w = r["windows"]
    L += [f"Validation (walk-forward, decisions) {w['validation'][0]}..{w['validation'][1]}; previously examined (not optimised on) "
          f"{(w['previously_examined'] or ['–', '–'])[0]}..{(w['previously_examined'] or ['–', '–'])[1]}. US industries only.", "",
          "## Decision checks", "", "| Check | Pass |", "|---|---|"] + [f"| {k} | {'yes' if v else 'no'} |" for k, v in r["decision"]["checks"].items()]
    L += ["", "## Strategies (net of 10 bp costs)", "", "| Strategy | Window | CAGR | Vol | Sharpe | Max DD | Turnover/yr | Avg equity |", "|---|---|---|---|---|---|---|---|"]
    for k, v in r["performance"].items():
        for wn in ("validation", "previously_examined"):
            m = v.get(wn, {})
            if "cagr" in m:
                L.append(f"| {k} | {wn} | {_p(m['cagr'])} | {_p(m['vol'], dp=1)} | {_p(m['sharpe'], False, 2)} | {_p(m['max_drawdown'])} | "
                         f"{_p(m['turnover_annual'], False, 1)}x | {m['avg_exposure']:.0%} |")
    L += ["", "## Paired comparisons (Sharpe difference, 95% block-bootstrap CI)", "", "| Comparison | Window | Excess return diff /yr | HAC t | Sharpe diff | 95% CI |", "|---|---|---|---|---|---|"]
    for k, v in r["comparisons"].items():
        for wn, x in v.items():
            if "sharpe_diff" in x:
                ci = x["sharpe_diff_ci95"]
                L.append(f"| {k} | {wn} | {_p(x['excess_return_diff_annual'])} | {_p(x['t_hac'], False, 2)} | {_p(x['sharpe_diff'], False, 3)} | "
                         f"{_p(ci[0], False, 3)} to {_p(ci[1], False, 3)} |")
    if r.get("factorial_sharpe"):
        L += ["", "## Engine increments (validation Sharpe)", ""] + [f"- {k}: {v:+.3f}" for k, v in r["factorial_sharpe"].items()]
    L += ["", "## Engine A: relative selection IC by horizon (validation)", "", "| Score | 1m | 3m | 6m | 12m | sector-neutral 1m | 2016-26 1m |", "|---|---|---|---|---|---|---|"]
    for n, v in r["engine_a"]["ic"].items():
        cells = [f"{_p(v[h]['validation'].get('mean_ic'), False, 3)} (t {_p(v[h]['validation'].get('t_hac'), False, 1)})" for h in ("1", "3", "6", "12") if h in v] or \
                [f"{_p(v[h]['validation'].get('mean_ic'), False, 3)} (t {_p(v[h]['validation'].get('t_hac'), False, 1)})" for h in HORIZONS]
        v1 = v.get("1") or v.get(1)
        L.append(f"| {n} | " + " | ".join(cells) + f" | {_p(v1['validation'].get('sector_neutral_ic'), False, 3)} | {_p(v1['previously_examined'].get('mean_ic'), False, 3)} |")
    L += ["", "## Engine B: macro hypotheses (validation; supported = HAC |t| > 2 in the expected direction and same sign in both subperiods)", "",
          "| Id | Hypothesis | Horizons supported | 12m diff (t) |", "|---|---|---|---|"]
    for hpt in r["engine_b"]["hypotheses"]:
        b = hpt["by_horizon"]
        v12 = (b.get("12") or b.get(12) or {}).get("validation", {})
        L.append(f"| {hpt['id']} | {hpt['text']} | {hpt['supported_horizons'] or 'none'} | {_p(v12.get('diff'))} ({_p(v12.get('t'), False, 1)}) |")
    L += ["", "## Out-of-sample R2 for the market (walk-forward)", "", "| Horizon | State | Excess return R2 (DM t) | Volatility R2 (DM t) |", "|---|---|---|---|"]
    for h, d in r["engine_b"]["oos_r2"].items():
        for k, x in d.get("mkt_excess", {}).items():
            vv = d.get("mkt_vol", {}).get(k, {})
            L.append(f"| {h}m | {k} | {_p(x.get('r2_oos'), dp=2)} ({_p(x.get('dm_t'), False, 1)}) | {_p(vv.get('r2_oos'), dp=2)} ({_p(vv.get('dm_t'), False, 1)}) |")
    L += ["", "## Attribution vs EW industries (validation, % per year, arithmetic)", "", "| Strategy | Cash/exposure | Allocation | Selection | Interaction | Costs | Total |", "|---|---|---|---|---|---|---|"]
    for k, a in r["attribution"].items():
        t = a["total"]
        L.append(f"| {k} | " + " | ".join(_p(t[c]["annual"], dp=2) for c in ("cash_and_exposure", "allocation", "selection", "interaction", "costs", "active_total")) + " |")
    L += ["", "## Excess return by regime at formation (validation, % per year)", "", "| Strategy | " + " | ".join(PHASES) + " |", "|---|---|---|---|---|"]
    for k, v in r["by_regime"].items():
        L.append(f"| {k} | " + " | ".join(_p(v[p]["excess_annual"]) for p in PHASES) + " |")
    s = r["sensitivity"]
    L += ["", "## Sensitivity grid (55 overlays on selection)", "",
          f"Best {s['best']} Sharpe {s['best_sharpe']:.3f} vs selection-only {s['selection_only_sharpe']:.3f}; Reality Check p {_p(s['reality_check_p'], False, 3)}, "
          f"SPA p {_p(s['spa_p'], False, 3)}, PBO {_p(s['pbo'], False, 2)}; walk-forward chooser Sharpe {_p(s['walk_forward']['metrics'].get('sharpe'), False, 3)}.",
          "", f"Engine check vs backtest.simulate: {r['engine_check']}"]
    if r.get("investable_check"):
        ic = r["investable_check"]
        L += ["", f"## Investable ETF check {ic.get('window')}", "", ic.get("note", "")]
        for k, m in (ic.get("metrics") or {}).items():
            if "cagr" in m:
                L.append(f"- {k}: CAGR {_p(m['cagr'])}, Sharpe {_p(m['sharpe'], False, 2)}, max DD {_p(m['max_drawdown'])}")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ CLI
def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="Stage 6: macro allocation vs relative selection (research only)")
    ap.add_argument("--source", choices=["french", "snapshot"], default="french")
    ap.add_argument("--cache", type=Path, default=Path("research/cache"))
    ap.add_argument("--snapshot-dir", type=Path, default=Path("research/data"))
    ap.add_argument("--write-snapshot", action="store_true", help="save the downloaded monthly panel (hashed) to --snapshot-dir")
    ap.add_argument("--out", type=Path, default=Path("docs/research"))
    ap.add_argument("--history-dir", type=Path, default=Path("docs/history"))
    a = ap.parse_args(argv)
    if a.source == "snapshot":
        snap = rd.load_snapshot(a.snapshot_dir)
        if snap is None:
            raise SystemExit(f"no snapshot in {a.snapshot_dir}")
        rets, factors, bm, macro = snap["returns"], snap["factors"], snap.get("bm"), snap.get("macro")
        dh = rd.sha256(json.dumps({k: v["sha256"] for k, v in snap["manifest"]["files"].items()}, sort_keys=True))
    else:
        ds = rd.french_dataset(a.cache)
        rets, factors, bm = ds["returns"], ds["factors"], ds["bm_annual"]
        rets = rets[[c for c in rets.columns if c in rd.F49_SECTOR]]
        mm = rd.load_macro(a.cache, rets.index.to_timestamp(how="end").normalize(), rets.index)
        macro = pd.concat(mm, axis=1) if mm else None
        if a.write_snapshot:
            man = rd.save_snapshot(a.snapshot_dir, rets, factors, bm, macro, {
                "french": "Kenneth R. French Data Library: 49_Industry_Portfolios (value-weighted), F-F_Research_Data_5_Factors_2x3, F-F_Momentum_Factor",
                "alfred": "ALFRED first releases (output_type=4) of INDPRO and CPIAUCSL, YoY known at each month end",
                "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")})
            log.info("snapshot written: %s", {k: v["sha256"][:12] for k, v in man["files"].items()})
        dh = ds["hash"]
    if macro is None:
        raise SystemExit("macro first releases unavailable (FRED_API_KEY needed); the allocation engine cannot be tested without them")
    ms = rd.macro_state(macro["growth_yoy"], macro["infl_yoy"])
    cov = [rd.coverage("49 industry returns (French)", rets, "reconstructed index proxy", "yes (CRSP, survivorship-free)", False),
           rd.coverage("FF market and T-bill", factors[["Mkt-RF", "RF"]], "reconstructed index", "yes", False),
           rd.coverage("Phase (first-release INDPRO)", ms.phase, "derived", "yes", False),
           rd.coverage("Inflation direction (first-release CPI)", ms.infl_dir, "derived", "yes", False, "starts 1972: quadrant tests cover 1973+")]
    etf = None
    e = rd.etf_dataset(a.history_dir)
    if e is not None:
        mm = rd.load_macro(a.cache, e["returns"].index.to_timestamp(how="end").normalize(), e["returns"].index)
        if mm:
            rf = factors["RF"].reindex(e["returns"].index).ffill()
            e["factors"] = pd.DataFrame({"RF": rf, "Mkt-RF": e["benchmarks"].get("SPY", pd.Series(dtype=float)).reindex(e["returns"].index) - rf})
            full = pd.concat(rd.load_macro(a.cache, pd.date_range("1990-01-31", e["returns"].index[-1].to_timestamp(how="end"), freq="ME"),
                                           pd.period_range("1990-01", e["returns"].index[-1], freq="M")), axis=1)
            e["ms"] = rd.macro_state(full.growth_yoy, full.infl_yoy).reindex(e["returns"].index)
            etf = e
    res = run(rets, rd.F49_SECTOR, factors, bm, ms, a.out, a.source, dh, a.out / "registry.json", cov, etf)
    log.info("separation: %s. %s", res["status"], res["decision"]["verdict"])


if __name__ == "__main__":
    main()
