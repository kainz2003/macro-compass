"""Phase 6A stock research: point-in-time monthly panel, candidate-factor tests, recommendation accuracy and monthly
top-10 portfolio backtests (research and paper only; production stock-v1 is untouched).

DATA AND HONESTY RULES
  Fundamentals  SEC Company Facts history (financials.py): a value is usable only from the day after its filing date;
                restatements stay invisible until filed. Yahoo fields and analyst estimates have no dates and are
                excluded from every historical score.
  Prices        monthly total-return closes (dividend-adjusted) for returns; split-adjusted closes for market cap.
  Market cap    split-adjusted close x shares outstanding filed before the date (cover page / balance sheet); missing
                when no dated share count exists (never weighted-average diluted shares).
  Universe      config.UNIVERSE = today's survivors. Every historical result is a CURRENT-UNIVERSE SIMULATION: firms
                that were delisted, acquired or failed before today are absent (survivorship bias, usually flattering).
                Industry classification is today's. A held stock whose prices stop is exited at its last price
                (delisting return unknown) and counted.
  stock-v1      only partly reconstructable: forward P/E and analyst inputs have no history, so 'v1 (partial)' uses
                SEC trailing earnings yield for value and drops the analyst factor; regime needs dated macro data.
  Macro         ALFRED first-release phase (research_data.macro_state) when FRED_API_KEY is set; otherwise the macro
                comparisons are skipped, never run on revised data.
  Costs         zero trading costs by instruction ("No trading costs assumed"); turnover is still reported.

FACTOR PROTOCOL (fixed before any real-data run)
  Factors       gross profitability, accruals, asset growth, net share issuance 12m and 36m (metrics.EXPERIMENTAL),
                each signed by its expected direction and used only where applicable.
  Horizons      1, 3, 6, 12 months (total return); primary horizon 3 months.
  Periods       chronological: train first 50% of months, validation next 25%, holdout last 25%, each label window
                purged at segment ends (h months). The holdout is computed once and never used to choose anything.
  Tests         monthly rank IC, IC information ratio, Newey-West t and p, block-bootstrap CI, top-minus-bottom tercile
                spread, Fama-MacBeth incremental slope controlling for stock-v2, momentum and size, coverage,
                subgroups, top-quintile portfolio return and turnover. Holm correction across all factor x horizon
                validation tests.
  Normalising   each factor is scored INDUSTRY-NEUTRAL: direction-signed robust z within the narrowest peer group with
                >= 5 applicable companies (Yahoo industry -> archetype; sector/universe only for share issuance, whose
                scope is the universe), with the stock-v2 small-group shrinkage. Coverage is measured against the stocks
                for which the factor is applicable. The global (cross-industry) version is computed alongside and the
                difference reported. Fama-MacBeth regressions include sector fixed effects.
  Selection     uses TRAIN + VALIDATION only, on prices masked after the validation period: selected (promising) when
                train and validation IC > 0 at the primary horizon, Holm-adjusted validation p < 0.10 at some horizon,
                coverage >= 50% and >= 20 stocks; rejected when validation IC <= 0 at 1m and 3m; else inconclusive.
                The selected set and a fixed 10% weight each are FROZEN at the end of validation.
  Holdout       evaluated once: the frozen combination (v2 + selected factors) against stock-v2, and each factor's
                holdout diagnostics. 'validated' = selected and confirmed by the holdout (IC > 0, p < 0.05, Fama-MacBeth
                t > 2, spread >= 2%/yr); it is a label only and never changes the frozen set, weights or strategies.
  Nothing is promoted automatically; stock-v2 weights are not changed by this module.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, recommend, portfolio, scoring, stats, stockscore
from . import metrics as mt
from . import research as rs
from . import separation as sp

log = logging.getLogger("compass")
HORIZONS = [1, 3, 6, 12]
ACC_HORIZONS = [1, 3, 6, 12, 24]
PRIMARY_H = 3
TOP_N = 10
FACTOR_WEIGHT = 0.10          # fixed, illustrative weight when a candidate factor is added to stock-v2 in backtests
MIN_STOCKS = 20
NO_COSTS = "No trading costs assumed."


# ------------------------------------------------------------------ panel
def month_ends(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(sorted(set(idx.to_period("M").to_timestamp(how="end").normalize())))


def region_of(country: str | None) -> str:
    return "US" if (country or "").strip() in ("United States", "USA", "US") else ("non-US" if country else "unknown")


def build_panel(D: dict, start: str | None = None, progress: bool = False) -> dict:
    """D: {universe: [{ticker, sector, industry, country}], tr: DataFrame (month-end total-return index),
    close: DataFrame (month-end split-adjusted close), splits: {ticker: [(date, ratio)]}, histories: {ticker: SEC
    history}, ms: macro state DataFrame indexed by month Period (optional)}.
    Returns {months, frames: {month: DataFrame}} with one row per stock that had a price that month."""
    tr, close = D["tr"], D["close"]
    months = [m for m in tr.index if start is None or m >= pd.Timestamp(start)]
    uni = {u["ticker"]: u for u in D["universe"]}
    ms = D.get("ms")
    frames = {}
    for k, t in enumerate(months):
        i = tr.index.get_loc(t)
        live = [c for c in tr.columns if c in uni and pd.notna(tr.iat[i, tr.columns.get_loc(c)])]
        if len(live) < 5:
            continue
        mom = {}
        for c in live:
            s = tr[c]
            m12 = s.iloc[i - 1] / s.iloc[i - 12] - 1 if i >= 12 and pd.notna(s.iloc[i - 12]) and pd.notna(s.iloc[i - 1]) else None
            m6 = s.iloc[i] / s.iloc[i - 6] - 1 if i >= 6 and pd.notna(s.iloc[i - 6]) else None
            mom[c] = {"mom_12_1": m12, "mom_6m": m6}
        rows = [{"ticker": c, "sector": uni[c]["sector"], "industry": uni[c].get("industry")} for c in live]
        asof = t.date().isoformat()
        px = {c: (float(close.at[t, c]) if c in close and pd.notna(close.at[t, c]) else None) for c in live}
        v2 = stockscore.build_pit(rows, D["histories"], px, mom, asof, D.get("splits"))
        from . import financials as fm
        mc = {c: fm.market_cap_as_of(px[c], D["histories"].get(c) or {}, asof, (D.get("splits") or {}).get(c)) for c in live}
        phase = infl = None
        if ms is not None:
            p = t.to_period("M")
            if p in ms.index and isinstance(ms.at[p, "phase"], str):
                phase, infl = ms.at[p, "phase"], ms.at[p, "infl_dir"]
        df = pd.DataFrame([{
            "ticker": c, "sector": uni[c]["sector"], "industry": uni[c].get("industry"), "region": region_of(uni[c].get("country")),
            "archetype": v2[c]["archetype"], "v2": v2[c]["score"], "v2_conf": v2[c]["confidence"]["score"],
            **{f"v2_{f}": (v2[c]["factors"].get(f) or {}).get("score") for f in config.STOCK_V2["factors"]},
            **{f"x_{k_}": (v2[c]["experimental"].get(k_) or {}).get("value") if (v2[c]["experimental"].get(k_) or {}).get("status") == "reported" else None
               for k_ in mt.EXPERIMENTAL},
            "acq_flag": bool((v2[c]["experimental"].get("asset_growth") or {}).get("acquisition_flag")),
            "mcap": (mc[c] or {}).get("value"), "roe": _metric(v2[c], "roe"), "op_margin": _metric(v2[c], "op_margin"),
            "ey": _metric(v2[c], "earnings_yield"), "nd_ebitda": _metric(v2[c], "net_debt_ebitda"),
            "mom_12_1": mom[c]["mom_12_1"], "mom_6m": mom[c]["mom_6m"], "close": px[c],
            "contrib": v2[c]["contributions"]} for c in live]).set_index("ticker")
        v1, parts, v1cov = v1_partial(df, phase, infl, with_parts=True)
        df["v1"], df["v1_quality"], df["v1_value"], df["v1_cov"] = v1, parts["quality"], parts["value"], v1cov
        df.attrs.update(phase=phase, infl_dir=infl)
        frames[t] = df
        if progress and k % 12 == 0:
            log.info("panel %s: %d stocks", asof, len(df))
    return {"months": sorted(frames), "frames": frames}


def _metric(v2rec: dict, mid: str):
    if mid == "_mcap":
        return None
    for m in v2rec["metrics"]:
        if m["id"] == mid and m.get("status") in stockscore.USABLE:
            return m.get("value")
    return None


def v1_partial(df: pd.DataFrame, phase: str | None, infl, with_parts: bool = False):
    """Production stock-v1 formula with only the inputs that have dated history: regime tilt (needs dated macro),
    momentum 0.7 z(12-1) + 0.3 z(6m), quality within sector (SEC ROE, operating margin), value within sector using
    SEC trailing earnings yield in place of forward earnings yield. Analyst factor dropped. Production weights."""
    d = df.copy()
    tilts = scoring.sector_tilts(phase, int(infl) if infl is not None and not (isinstance(infl, float) and math.isnan(infl)) else 0) if phase else {}
    d["tilt"] = d.sector.map(tilts) if phase else np.nan
    d["roe_c"] = pd.to_numeric(d.roe, errors="coerce").clip(-0.5, 1.0)
    d["op_margin"] = pd.to_numeric(d.op_margin, errors="coerce")
    d["ey"] = pd.to_numeric(d.ey, errors="coerce")
    q = scoring._nanmean([scoring.z_within(d, "roe_c", "sector") * 0.5, scoring.z_within(d, "op_margin", "sector") * 0.5], [0.5, 0.5])
    parts = {"regime": scoring.z(d.tilt) if phase else pd.Series(np.nan, index=d.index),
             "momentum": scoring._nanmean([scoring.z(pd.to_numeric(d.mom_12_1, errors="coerce")) * 0.7,
                                           scoring.z(pd.to_numeric(d.mom_6m, errors="coerce")) * 0.3], [0.7, 0.3]),
             "quality": q, "value": scoring.z_within(d, "ey", "sector")}
    w = {k: v for k, v in config.STOCK_WEIGHTS.items() if k != "analyst"}
    s, cov = scoring.combine(parts, w)
    return (s, parts, cov) if with_parts else s


def fwd_returns(tr: pd.DataFrame, months: list, h: int) -> pd.DataFrame:
    """Total return from month-end t to month-end t+h; NaN when either price is missing (incomplete or delisted)."""
    T = tr.reindex(sorted(set(tr.index) | set(months)))
    return (T.shift(-h) / T - 1).reindex(months)


def stacked(panel: dict, col: str) -> pd.DataFrame:
    return pd.DataFrame({t: panel["frames"][t][col] for t in panel["months"]}).T


# ------------------------------------------------------------------ factor research
def _ic_rows(score: pd.DataFrame, fwd: pd.DataFrame, min_n: int = 15) -> pd.Series:
    s, f = score.align(fwd, join="inner")
    s, f = s.apply(pd.to_numeric, errors="coerce"), f.apply(pd.to_numeric, errors="coerce")
    mask = s.notna() & f.notna()
    rs_, rf_ = s.where(mask).rank(axis=1), f.where(mask).rank(axis=1)
    rs_, rf_ = rs_.sub(rs_.mean(axis=1), axis=0), rf_.sub(rf_.mean(axis=1), axis=0)
    ic = (rs_ * rf_).sum(axis=1) / np.sqrt((rs_ ** 2).sum(axis=1) * (rf_ ** 2).sum(axis=1))
    return ic.where(mask.sum(axis=1) >= min_n)


def _ic_stats(ic: pd.Series, h: int) -> dict:
    ic = ic.dropna()
    if len(ic) < stats.MIN_OBS:
        return {"months": len(ic), "mean_ic": None, "note": "insufficient months"}
    nw = stats.newey_west_t(ic.values, lags=max(h - 1, stats.andrews_lags(ic.values)))
    ci = stats.block_bootstrap_ci(ic.values, overlap=h, reps=500)
    sd = ic.std(ddof=1)
    return {"months": len(ic), "mean_ic": nw["mean"], "ic_ir": float(ic.mean() / sd * np.sqrt(12 / h)) if sd > 0 else None,
            "t_hac": nw["t"], "p": nw.get("p_two_sided"), "ci95": [ci["lo"], ci["hi"]], "hit_rate": float((ic > 0).mean())}


def segments(months: list) -> dict:
    n = len(months)
    a, b = int(n * 0.5), int(n * 0.75)
    return {"train": months[:a], "validation": months[a:b], "holdout": months[b:]}


def purge(seg: list, months: list, h: int) -> list:
    """Drop the last h months of a segment: their forward windows would reach into the next segment."""
    if not seg:
        return seg
    last = months.index(seg[-1])
    return [m for m in seg if months.index(m) <= last - h]


def holm(pvals: dict) -> dict:
    items = sorted((p, k) for k, p in pvals.items() if p is not None)
    m, out, run = len(items), {}, 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def fama_macbeth(y: pd.DataFrame, X: dict, groups: pd.DataFrame | None = None) -> dict:
    """Cross-sectional rank regressions each month; slope series of the first regressor with Newey-West t. With
    `groups` (e.g. sector per stock per month) the ranks are demeaned within group first: sector fixed effects, so
    industry-level return differences cannot be credited to the factor."""
    coefs = []
    keys = list(X)
    for t in y.index:
        cols = [X[k].loc[t] if t in X[k].index else pd.Series(dtype=float) for k in keys]
        df = pd.concat([y.loc[t].rename("y")] + [c.rename(k) for c, k in zip(cols, keys)], axis=1).apply(pd.to_numeric, errors="coerce").dropna()
        if len(df) < len(keys) + 10:
            continue
        r = df.rank()
        if groups is not None and t in groups.index:
            g = groups.loc[t].reindex(r.index)
            r = r.groupby(g).transform(lambda c: c - c.mean()) if g.notna().all() else r
        r = (r - r.mean()) / r.std(ddof=0).replace(0, np.nan)
        r = r.dropna(axis=1, how="all")
        if "y" not in r or keys[0] not in r:
            continue
        ks = [k for k in keys if k in r]
        A = np.column_stack([np.ones(len(r))] + [r[k].fillna(0).values for k in ks])
        coefs.append(np.linalg.lstsq(A, r["y"].fillna(0).values, rcond=None)[0][1])
    if len(coefs) < stats.MIN_OBS:
        return {"months": len(coefs), "t_hac": None}
    nw = stats.newey_west_t(np.array(coefs))
    return {"months": len(coefs), "slope": nw["mean"], "t_hac": nw["t"], "controls": keys[1:] + (["sector fixed effects"] if groups is not None else [])}


def spread(score: pd.DataFrame, fwd: pd.DataFrame, h: int) -> float | None:
    s, f = score.align(fwd, join="inner")
    s, f = s.apply(pd.to_numeric, errors="coerce"), f.apply(pd.to_numeric, errors="coerce")
    hi = f.where(s.ge(s.quantile(2 / 3, axis=1), axis=0)).mean(axis=1)
    lo = f.where(s.le(s.quantile(1 / 3, axis=1), axis=0)).mean(axis=1)
    d = (hi - lo).dropna()
    return float(d.mean() * 12 / h) if len(d) >= 12 else None


# ------------------------------------------------------------------ industry-neutral candidate factors
def neutral_month(df: pd.DataFrame, f: str) -> pd.Series:
    """Peer-relative score of candidate factor `f` within one month: direction-signed robust z (median / MAD,
    clipped) within the narrowest peer group with >= min_peers applicable values - Yahoo industry, then archetype,
    then (only for metrics comparable across industries) sector and universe - with the stock-v2 small-group
    shrinkage. Stocks where the factor is inapplicable or has no comparable peers stay missing. Raw (absolute) values
    are kept separately in the panel as x_<factor>."""
    from .stockscore import LEVELS, SCOPE_LEVELS, robust_z
    S = config.STOCK_V2
    c = mt.CATALOG[f]
    out = pd.Series(np.nan, index=df.index)
    if f"x_{f}" not in df:
        return out
    x = pd.to_numeric(df[f"x_{f}"], errors="coerce")
    ok = x.notna() & ~df.archetype.isin(mt.NOT_APPLICABLE[f])
    out = pd.Series(np.nan, index=df.index)
    if ok.sum() == 0:
        return out
    allowed = LEVELS[:SCOPE_LEVELS[c["scope"]]]
    keys = {"industry": df.industry.fillna("?" + df.index.to_series()), "archetype": df.archetype, "sector": df.sector,
            "universe": pd.Series("all", index=df.index)}
    for t in x.index[ok]:
        grp = {lv: x[ok & (keys[lv] == keys[lv][t])] for lv in allowed}
        lvl = next((lv for lv in allowed if len(grp[lv]) >= S["min_peers"]), None)
        if lvl is None:
            continue
        z = robust_z(grp[lvl].values.astype(float), float(x[t]), c["direction"], S["z_clip"])
        n0 = len(grp["industry"])
        if lvl != "industry" and n0 >= S["min_narrow"]:
            w = n0 / (n0 + S["shrink_k"])
            z = w * robust_z(grp["industry"].values.astype(float), float(x[t]), c["direction"], S["z_clip"]) + (1 - w) * z
        out[t] = z
    return out


def attach_neutral(panel: dict) -> None:
    """Compute each candidate factor's industry-neutral score once per month (column n_<factor>)."""
    for t in panel["months"]:
        df = panel["frames"][t]
        for f in mt.EXPERIMENTAL:
            if f"n_{f}" not in df:
                df[f"n_{f}"] = neutral_month(df, f)


def neutral_panel(panel: dict, f: str) -> pd.DataFrame:
    attach_neutral(panel)
    return stacked(panel, f"n_{f}").apply(pd.to_numeric, errors="coerce")


def eligible_counts(panel: dict, f: str) -> pd.Series:
    """Stocks for which the factor is economically applicable each month (coverage denominator)."""
    return pd.Series({t: int((~panel["frames"][t].archetype.isin(mt.NOT_APPLICABLE[f])).sum()) for t in panel["months"]})


# ------------------------------------------------------------------ factor research: selection (train + validation) vs holdout diagnostics
def _variant(x: pd.DataFrame, fwd: dict, seg: dict, months: list, ctrl: dict, sector: pd.DataFrame) -> dict:
    out = {}
    for h in HORIZONS:
        ic = _ic_rows(x, fwd[h])
        r = {name: _ic_stats(ic.reindex(purge(ms_, months, h) if name != "holdout" else ms_), h) for name, ms_ in seg.items()}
        explo = purge(seg["train"], months, h) + purge(seg["validation"], months, h)
        r["spread_annual"] = {"exploration": spread(x.reindex(explo), fwd[h].reindex(explo), h),
                              "holdout": spread(x.reindex(seg["holdout"]), fwd[h].reindex(seg["holdout"]), h)}
        X = {"factor": x} | ctrl
        r["fama_macbeth"] = {w: fama_macbeth(fwd[h].reindex(mm), {k: v.reindex(mm) for k, v in X.items()}, sector.reindex(mm))
                             for w, mm in (("exploration", explo), ("holdout", seg["holdout"]))}
        out[h] = r
    return out


def factor_research(panel: dict, tr: pd.DataFrame) -> dict:
    """Two separate products:
      selection  uses TRAIN and VALIDATION months only, with forward returns computed from prices that are masked
                 after the validation period (holdout returns cannot leak, by construction). It decides which factors
                 enter the frozen combination.
      diagnostics individual-factor results including the holdout, for information only; they never change the
                 selection, the weights or any strategy."""
    months = panel["months"]
    seg = segments(months)
    val_end = seg["validation"][-1]
    tr_sel = tr.where(pd.Series(tr.index <= val_end, index=tr.index), axis=0)
    fwd = {h: fwd_returns(tr, months, h) for h in HORIZONS}
    fwd_sel = {h: fwd_returns(tr_sel, months, h) for h in HORIZONS}
    v2, mom, size, region, sector = (stacked(panel, c) for c in ("v2", "mom_12_1", "mcap", "region", "sector"))
    ctrl = {"v2": v2, "momentum": mom}
    if size.apply(pd.to_numeric, errors="coerce").notna().any().any():
        ctrl["size"] = np.log(size.apply(pd.to_numeric, errors="coerce").where(lambda d: d > 0))
    trval = seg["train"] + seg["validation"]
    out, pv_sel = {}, {}
    for f in mt.EXPERIMENTAL:
        raw = stacked(panel, f"x_{f}").apply(pd.to_numeric, errors="coerce")
        app = pd.DataFrame({t: ~panel["frames"][t].archetype.isin(mt.NOT_APPLICABLE[f]) for t in months}).T.reindex(columns=raw.columns).fillna(False)
        glob = raw.where(app) * mt.CATALOG[f]["direction"]
        neu = neutral_panel(panel, f).reindex(columns=raw.columns)
        elig = eligible_counts(panel, f).replace(0, np.nan)
        cov = lambda df, mm: float((df.reindex(mm).notna().sum(axis=1) / elig.reindex(mm)).mean())  # noqa: E731
        res = {"label": mt.CATALOG[f]["label"], "definition": mt.CATALOG[f]["definition"], "direction": mt.CATALOG[f]["direction"],
               "applicable_to": "all archetypes" if not mt.NOT_APPLICABLE[f] else "all except " + ", ".join(sorted(mt.NOT_APPLICABLE[f])),
               "normalisation": f"industry-neutral robust z (peer scope: {mt.CATALOG[f]['scope']}, min {config.STOCK_V2['min_peers']} peers)",
               "coverage": round(cov(neu, months), 3), "coverage_global": round(cov(glob, months), 3),
               "avg_eligible_stocks": round(float(elig.mean()), 1), "avg_stocks": round(float(neu.notna().sum(axis=1).mean()), 1)}
        # ---- selection statistics (train + validation, masked prices)
        sel_h = {}
        for h in HORIZONS:
            ic = _ic_rows(neu, fwd_sel[h])
            sel_h[h] = {name: _ic_stats(ic.reindex(purge(seg[name], months, h)), h) for name in ("train", "validation")}
            pv_sel[f"{f}|{h}"] = sel_h[h]["validation"].get("p")
        res["selection_stats"] = {"horizons": sel_h, "coverage": round(cov(neu, trval), 3),
                                  "avg_stocks": round(float(neu.reindex(trval).notna().sum(axis=1).mean()), 1)}
        # ---- diagnostics (full sample incl. holdout) for both normalisations
        res["neutral"] = _variant(neu, fwd, seg, months, ctrl, sector)
        res["global"] = _variant(glob, fwd, seg, months, ctrl, sector)
        res["horizons"] = res["neutral"]                    # primary diagnostics
        cmp_ = {}
        for h in HORIZONS:
            a = (res["neutral"][h]["validation"].get("mean_ic"), res["global"][h]["validation"].get("mean_ic"))
            cmp_[h] = {"ic_neutral": a[0], "ic_global": a[1], "difference": None if None in a else a[0] - a[1],
                       "material": None if None in a else bool(abs(a[0] - a[1]) >= 0.02 or np.sign(a[0]) != np.sign(a[1]))}
        res["neutral_vs_global"] = cmp_
        ic_by = {}
        explo = purge(seg["train"], months, PRIMARY_H) + purge(seg["validation"], months, PRIMARY_H)
        for gname, G in (("region", region), ("sector", sector)):
            for g in sorted(set(G.reindex(explo).stack().dropna())):
                ic_g = _ic_rows(neu.reindex(explo).where(G.reindex(explo) == g), fwd[PRIMARY_H].reindex(explo), min_n=8).dropna()
                if len(ic_g) >= stats.MIN_OBS:
                    ic_by.setdefault(gname, {})[g] = {"mean_ic": round(float(ic_g.mean()), 4), "months": len(ic_g)}
        half = explo[: len(explo) // 2], explo[len(explo) // 2:]
        ic_p = _ic_rows(neu, fwd[PRIMARY_H])
        ic_by["period"] = {f"{p[0].date()}..{p[-1].date()}": _ic_stats(ic_p.reindex(p), PRIMARY_H).get("mean_ic") for p in half if p}
        res["subgroups"] = ic_by
        res["portfolio"] = factor_portfolio(neu, panel, tr)
        if f == "asset_growth":
            res["acquisition_sensitivity"] = acquisition_sensitivity(panel, fwd, seg, months, neu, elig)
        out[f] = res
    adj = holm(pv_sel)
    for f, res in out.items():
        for h in HORIZONS:
            res["selection_stats"]["horizons"][h]["validation"]["p_holm"] = adj.get(f"{f}|{h}")
            res["horizons"][h]["validation"]["p_holm"] = adj.get(f"{f}|{h}")
        res["selection"] = select(res)
        res["classification"] = diagnostic_class(res)
        # would the decision differ under global normalisation? (reported, not used)
        g_ok = all((res["global"][PRIMARY_H][k].get("mean_ic") or 0) > 0 for k in ("train", "validation"))
        res["neutral_vs_global_decision"] = {"neutral_selected": res["selection"]["selected"], "global_consistent_sign": g_ok}
    frozen = {"factors": [f for f, v in out.items() if v["selection"]["selected"]], "weight_each": FACTOR_WEIGHT,
              "normalisation": "industry-neutral", "selected_using": [str(seg["train"][0].date()), str(val_end.date())],
              "frozen_at": str(val_end.date()), "holdout": [str(seg["holdout"][0].date()), str(seg["holdout"][-1].date())],
              "rule": "selected = train and validation IC > 0 at 3 months, Holm-adjusted validation p < 0.10 at some horizon, "
                      "coverage of eligible stocks >= 50% and >= 20 stocks (train + validation only)"}
    material = {f: [h for h, c in v["neutral_vs_global"].items() if c["material"]] for f, v in out.items()}
    return {"segments": {k: [str(v[0].date()), str(v[-1].date())] if v else None for k, v in seg.items()},
            "n_tests": len([p for p in pv_sel.values() if p is not None]), "factors": out, "frozen": frozen,
            "neutral_vs_global_summary": {"material_horizons": material, "any_material": any(material.values()),
                                          "definition": "material = validation mean IC differs by >= 0.02 or changes sign"},
            "reference": {name: {h: _ic_stats(_ic_rows(stacked(panel, name), fwd[h]), h) for h in HORIZONS} for name in ("v2", "v1")}}


def acquisition_sensitivity(panel: dict, fwd: dict, seg: dict, months: list, neu: pd.DataFrame, elig: pd.Series) -> dict:
    """Asset growth with and without acquisition-flagged observations (goodwill up by > 10% of prior assets). The main
    factor keeps every eligible observation; this is a separate diagnostic (never used for selection) showing whether
    acquisitions drive the relationship. The ex-acquisition version is re-normalised within peers without the flagged
    observations."""
    ex = {}
    flagged, valid = [], []
    for t in months:
        df = panel["frames"][t]
        x = pd.to_numeric(df["x_asset_growth"], errors="coerce")
        acq = df["acq_flag"].astype(bool) & x.notna()
        flagged.append(int(acq.sum()))
        valid.append(int(x.notna().sum()))
        d2 = df.copy()
        d2.loc[acq, "x_asset_growth"] = np.nan
        ex[t] = neutral_month(d2, "asset_growth")
    exn = pd.DataFrame(ex).T.reindex(columns=neu.columns)

    def version(x):
        r = {"coverage": round(float((x.notna().sum(axis=1) / elig.reindex(x.index)).mean()), 3), "horizons": {}}
        for h in HORIZONS:
            ic = _ic_rows(x, fwd[h])
            explo = purge(seg["train"], months, h) + purge(seg["validation"], months, h)
            r["horizons"][h] = {"exploration": _ic_stats(ic.reindex(explo), h), "holdout": _ic_stats(ic.reindex(seg["holdout"]), h),
                                "spread_exploration": spread(x.reindex(explo), fwd[h].reindex(explo), h),
                                "spread_holdout": spread(x.reindex(seg["holdout"]), fwd[h].reindex(seg["holdout"]), h)}
        return r
    a, b = version(neu), version(exn)
    diff = {}
    for h in HORIZONS:
        A, B = a["horizons"][h]["exploration"], b["horizons"][h]["exploration"]
        ia, ib = A.get("mean_ic"), B.get("mean_ic")
        sa, sb = a["horizons"][h]["spread_exploration"], b["horizons"][h]["spread_exploration"]
        diff[h] = {"ic_all": ia, "ic_ex_acquisitions": ib, "ic_difference": None if None in (ia, ib) else ia - ib,
                   "t_all": A.get("t_hac"), "t_ex_acquisitions": B.get("t_hac"),
                   "spread_difference": None if None in (sa, sb) else sa - sb,
                   "material": None if None in (ia, ib) else bool(abs(ia - ib) >= 0.02 or np.sign(ia) != np.sign(ib))}
    return {"all_observations": a, "excluding_acquisitions": b, "difference": diff,
            "flagged_share": round(sum(flagged) / max(1, sum(valid)), 3), "flagged_observations": sum(flagged),
            "note": "Diagnostic only. The main asset-growth factor keeps acquisition-flagged observations; selection is unaffected."}


def select(res: dict) -> dict:
    """Model-selection decision from train and validation data only (never the holdout)."""
    S_ = res["selection_stats"]
    H = S_["horizons"]
    tv = (H[PRIMARY_H]["train"].get("months") or 0) + (H[PRIMARY_H]["validation"].get("months") or 0)
    if tv < 36 or (S_.get("avg_stocks") or 0) < MIN_STOCKS or (S_.get("coverage") or 0) < 0.3:
        return {"selected": False, "decision": "inconclusive", "reason": f"insufficient data: {tv} train+validation months, "
                f"{S_.get('avg_stocks')} stocks on average, coverage {S_.get('coverage')}"}
    if H[PRIMARY_H]["validation"].get("mean_ic") is None:
        return {"selected": False, "decision": "inconclusive", "reason": "validation segment too short for inference"}
    v = lambda h: H[h]["validation"].get("mean_ic")  # noqa: E731
    if (v(1) is not None and v(1) <= 0) and (v(3) is not None and v(3) <= 0):
        return {"selected": False, "decision": "rejected", "reason": "validation IC not positive at 1 and 3 months"}
    ok = ((H[PRIMARY_H]["train"].get("mean_ic") or 0) > 0 and (v(PRIMARY_H) or 0) > 0 and S_["coverage"] >= 0.5
          and any(_lt(H[h]["validation"].get("p_holm"), 0.10) for h in HORIZONS))
    if not ok:
        return {"selected": False, "decision": "inconclusive", "reason": "no Holm-adjusted validation significance with consistent train and validation sign"}
    return {"selected": True, "decision": "promising", "reason": "train and validation IC positive and significant after Holm (train + validation only)"}


def diagnostic_class(res: dict) -> dict:
    """Reported class. promising / inconclusive / rejected come from the selection decision; 'validated' additionally
    requires the holdout diagnostic to confirm (IC > 0 with p < 0.05, Fama-MacBeth t > 2 with sector effects, spread
    >= 2%/yr). Holdout confirmation is information only: it never changes the frozen factor set."""
    sel = res["selection"]
    if not sel["selected"]:
        return {"class": sel["decision"], "reason": sel["reason"], "selected_for_combination": False}
    H = res["horizons"][PRIMARY_H]
    ho, fm, sp_ = H["holdout"], H["fama_macbeth"]["holdout"].get("t_hac"), H["spread_annual"]["holdout"]
    conf = (ho.get("mean_ic") or 0) > 0 and _lt(ho.get("p"), 0.05) and fm is not None and fm > 2 and sp_ is not None and sp_ >= 0.02
    return {"class": "validated" if conf else "promising", "selected_for_combination": True,
            "reason": ("holdout confirms (diagnostic only)" if conf else "selected on train + validation; holdout did not confirm all criteria (diagnostic only)")}


def _lt(x, lim) -> bool:
    return x is not None and x < lim


def factor_portfolio(x: pd.DataFrame, panel: dict, tr: pd.DataFrame) -> dict:
    """Top-quintile equal-weight monthly portfolio on the factor (zero costs): return, Sharpe, turnover."""
    W = pd.DataFrame(0.0, index=x.index, columns=x.columns)
    for t in x.index:
        r = x.loc[t].dropna()
        if len(r) >= 10:
            top = r[r >= r.quantile(0.8)].index
            W.loc[t, top] = 1 / len(top)
    run = _execute(W, tr, None)
    m = run[run.held]
    if len(m) < 12:
        return {"months": len(m)}
    r = m.net
    return {"months": len(m), "annual_return": float((1 + r).prod() ** (12 / len(r)) - 1), "sharpe": stats.sharpe((r - m.rf).values),
            "turnover_annual": float(m.turnover.mean() * 12)}


# ------------------------------------------------------------------ execution (separation.execute: verified equal to backtest.simulate)
def _execute(W: pd.DataFrame, tr: pd.DataFrame, rf: pd.Series | None) -> pd.DataFrame:
    rets = tr.reindex(columns=W.columns).pct_change(fill_method=None).reindex(W.index)
    P = {"rets": rets, "rf": (rf.reindex(W.index) if rf is not None else pd.Series(0.0, index=W.index))}
    return sp.execute(W.fillna(0.0), P, lag=0, cost_bps=0.0)


# ------------------------------------------------------------------ recommendation accuracy
def recommendations(panel: dict, model: str, n: int = TOP_N) -> list[dict]:
    out = []
    for t in panel["months"]:
        df = panel["frames"][t]
        s = pd.to_numeric(df[model], errors="coerce").dropna().sort_values(ascending=False)
        for rank, (tk, sc) in enumerate(s.head(n).items(), 1):
            r = df.loc[tk]
            out.append({"date": str(t.date()), "ticker": tk, "rank": rank, "score": round(float(sc), 2), "industry": r.industry,
                        "archetype": r.archetype, "sector": r.sector, "region": r.region,
                        "model": f"{'stock-v2 ' + config.STOCK_V2['version'] if model == 'v2' else 'stock-v1 (partial reconstruction)'}",
                        "contrib": r.contrib if model == "v2" else None})
    return out


def accuracy(panel: dict, D: dict, model: str) -> dict:
    tr, months = D["tr"], panel["months"]
    last = tr.index[-1]
    recs = recommendations(panel, model)
    bench = {b: D["bench"][b] for b in ("SPY", "ACWI") if b in D.get("bench", {})}
    res = {"model": model, "horizons": {}, "deciles": {}, "rank_ic": {}, "subgroups": {}}
    for h in ACC_HORIZONS:
        fwd = fwd_returns(tr, months, h)
        done = [t for t in months if tr.index.get_loc(t) + h <= tr.index.get_loc(last)]
        rows = [r for r in recs if pd.Timestamp(r["date"]) in done]
        vals = [fwd.at[pd.Timestamp(r["date"]), r["ticker"]] for r in rows]
        ok = [(r, v) for r, v in zip(rows, vals) if pd.notna(v)]
        missing = len(rows) - len(ok)
        hres = {"completed_months": len(done), "incomplete_months": len(months) - len(done), "recommendations": len(ok), "missing_forward_price": missing}
        if len(ok) >= 10:
            v = np.array([x[1] for x in ok])
            hres.update(mean=float(v.mean()), median=float(np.median(v)), hit_rate=float((v > 0).mean()))
            by_m = pd.Series([x[1] for x in ok], index=[x[0]["date"] for x in ok]).groupby(level=0).mean()
            for b, s in bench.items():
                bf = (s.shift(-h) / s - 1)
                ex = pd.Series({d: by_m[d] - bf.get(pd.Timestamp(d), np.nan) for d in by_m.index}).dropna()
                if len(ex) >= stats.MIN_OBS:
                    nw = stats.newey_west_t(ex.values, lags=max(h - 1, 1))
                    ci = stats.block_bootstrap_ci(ex.values, overlap=h, reps=500)
                    hres[f"excess_vs_{b}"] = {"mean": nw["mean"], "t_hac": nw["t"], "p": nw.get("p_two_sided"), "ci95": [ci["lo"], ci["hi"]],
                                              "months": len(ex), "beat_rate": float((ex > 0).mean())}
                elif len(ex):
                    hres[f"excess_vs_{b}"] = {"mean": float(ex.mean()), "months": len(ex), "note": "too few months for inference"}
        res["horizons"][h] = hres
        sc = stacked(panel, model).reindex(done)
        ic = _ic_rows(sc, fwd.reindex(done))
        res["rank_ic"][h] = _ic_stats(ic, h)
        if h in (1, 3, 12) and len(done):
            dec = {}
            for t in done:
                s_ = pd.to_numeric(panel["frames"][t][model], errors="coerce").dropna()
                if len(s_) < 20:
                    continue
                q = pd.qcut(s_.rank(method="first"), 10, labels=False) + 1
                f_ = fwd.loc[t].reindex(s_.index)
                for d, g in f_.groupby(q):
                    dec.setdefault(int(d), []).append(g.mean())
            res["deciles"][h] = {d: float(np.nanmean(v)) for d, v in sorted(dec.items())}
    # subgroups at the primary horizon
    fwd3 = fwd_returns(tr, months, PRIMARY_H)
    done3 = {str(t.date()) for t in months if tr.index.get_loc(t) + PRIMARY_H <= tr.index.get_loc(last)}
    for key in ("sector", "region", "archetype"):
        g = {}
        for r in recs:
            if r["date"] in done3:
                v = fwd3.at[pd.Timestamp(r["date"]), r["ticker"]]
                if pd.notna(v):
                    g.setdefault(r[key], []).append(v)
        res["subgroups"][key] = {k: {"n": len(v), "mean": float(np.mean(v)), "hit_rate": float(np.mean(np.array(v) > 0))} for k, v in g.items() if len(v) >= 10}
    res["recent"] = recs[-TOP_N * 3:]
    return res


# ------------------------------------------------------------------ monthly top-10 portfolios
def _signals(r, model: str = "v2") -> list:
    """Agreement signals for recommend.conviction, taken from the ranking model's own inputs:
      v1  12-1 momentum > 0, v1 quality z > 0 (SEC ROE / operating margin within sector), v1 value z > 0 (trailing E/P)
      v2  12-1 momentum > 0, v2 quality factor > 50, v2 valuation factor > 50 (also used by v2 + factor combinations)"""
    def b(x, thr):
        return (x > thr) if pd.notna(x) else None
    mom = b(r.mom_12_1, 0)
    if model == "v1":
        return [mom, b(r.get("v1_quality"), 0), b(r.get("v1_value"), 0)]
    return [mom, b(r.get("v2_quality"), 50), b(r.get("v2_valuation"), 50)]


def _reliability(r, model: str = "v2") -> float:
    """v1: share of v1 factor weight with data; v2: stock-v2 scoring confidence."""
    x = r.get("v1_cov") if model == "v1" else r.get("v2_conf")
    return float(x) if pd.notna(x) else 0.5


def target_weights(df: pd.DataFrame, score: pd.Series, method: str, n: int = TOP_N, model: str = "v2") -> tuple[dict, list]:
    """Top-n by score (stocks with a score and a price). equal: 1/n each (cash if fewer than n). conviction: existing
    recommend.conviction + portfolio.build (min score, conviction sizing, position and sector caps), with conviction
    inputs from the ranking model itself (_signals / _reliability) so a stock-v1 portfolio is not sized by stock-v2."""
    s = pd.to_numeric(score, errors="coerce").dropna()
    s = s[df.close.reindex(s.index).notna()].sort_values(ascending=False)
    if method == "equal":
        top = list(s.head(n).index)
        return {t: 1.0 / n for t in top}, top
    cands = []
    for tk, sc in s.head(3 * n).items():
        r = df.loc[tk]
        c, agree, lvl = recommend.conviction(float(sc), _signals(r, model), _reliability(r, model))
        cands.append({"id": tk, "proxy": tk, "score": float(sc), "conviction": c, "sector": r.sector, "iso3": None})
    pf = portfolio.build(cands, n, "conviction")
    w = {p["proxy"]: p["weight"] for p in pf["positions"]}
    return w, list(w)


def strategies(panel: dict, frozen: list | None = None, frozen_at: str | None = None) -> dict:
    """Every strategy exists in an equal-weighted and a conviction-weighted version that share the same score
    function (identical signals) and the same month-end rebalance dates; only the weighting differs."""
    S = {}
    macro_ok = any(panel["frames"][t].attrs.get("phase") for t in panel["months"])
    base = [("v1", "stock-v1 (partial reconstruction)", (lambda df: df["v1"]), [], False),
            ("v2", f"stock-v2 {config.STOCK_V2['version']}", (lambda df: df["v2"]), [], False)]
    base += [(f"v2+{f}", f"stock-v2 + {mt.CATALOG[f]['label'].lower()} ({FACTOR_WEIGHT:.0%} fixed, industry-neutral)",
              (lambda f_: lambda df: combo(df, [f_]))(f), [f], False) for f in mt.EXPERIMENTAL]
    if frozen:
        fz = list(frozen)
        base.append(("v2+promising", f"stock-v2 + frozen validation-selected factors ({', '.join(fz)}; {FACTOR_WEIGHT:.0%} each)",
                     lambda df: combo(df, fz), fz, False))
    if macro_ok:
        base.append(("v2_macro", "stock-v2 top 10 + macro exposure (50% equity in Contraction)", (lambda df: df["v2"]), [], True))
    for key, lab, fn, facs, macro in base:
        is_frozen = key == "v2+promising"
        for meth in ("equal", "conviction"):
            S[f"{key}_{meth}"] = {"label": f"{lab}, {meth}-weighted", "score": fn, "method": meth, "macro": macro, "factors": facs,
                                  "model": "v1" if key == "v1" else "v2",
                                  "selection_basis": "factors frozen on train + validation" if is_frozen else None,
                                  "frozen_at": frozen_at if is_frozen else None}
    return S


def combo(df: pd.DataFrame, factors: list) -> pd.Series:
    """stock-v2 with candidate factors added at a fixed FACTOR_WEIGHT each, using their INDUSTRY-NEUTRAL peer scores
    (50 + 20 z within comparable peers, see neutral_month); a stock without a usable peer score keeps its stock-v2
    score (weight renormalised). The weight is fixed in advance, never fitted."""
    base = pd.to_numeric(df.v2, errors="coerce")
    num, den = base * (1 - FACTOR_WEIGHT * len(factors)), pd.Series(1 - FACTOR_WEIGHT * len(factors), index=df.index)
    for f in factors:
        z = pd.to_numeric(df[f"n_{f}"], errors="coerce") if f"n_{f}" in df else neutral_month(df, f)
        sc = 50 + 20 * z
        num = num + (sc * FACTOR_WEIGHT).fillna(0)
        den = den + sc.notna() * FACTOR_WEIGHT
    return (num / den).where(base.notna())


def run_backtests(panel: dict, D: dict, frozen: list | None = None, frozen_at: str | None = None) -> dict:
    """Monthly top-10 portfolios. A strategy whose specification was chosen with data (the frozen v2+promising
    combination) has an inception date: the first month-end rebalance on or after its freeze date. Before that it holds
    nothing and has no returns, holdings or statistics."""
    tr, months = D["tr"], panel["months"]
    attach_neutral(panel)
    S = strategies(panel, frozen, frozen_at)
    macro_ok = any(panel["frames"][t].attrs.get("phase") for t in months)
    rf = D.get("rf")
    tickers = sorted(set().union(*[set(panel["frames"][t].index) for t in months]))
    rets = tr.reindex(columns=tickers).pct_change(fill_method=None)
    out = {}
    EW = pd.DataFrame(0.0, index=months, columns=tickers)
    for t in months:
        live = panel["frames"][t].index[panel["frames"][t].close.notna()]
        EW.loc[t, live] = 1 / len(live)
    sector_map = {}
    for t in months:                                       # latest known sector per ticker (delisted stocks included)
        sector_map.update(panel["frames"][t].sector.dropna().to_dict())
    secs = sorted(set(v for v in sector_map.values() if v))
    Pb = {"rets": rets.reindex(months), "sector": sector_map, "sectors": secs,
          "rf": (rf.reindex(months).fillna(0.0) if rf is not None else pd.Series(0.0, index=months))}
    ew_run = sp.execute(EW, Pb, lag=0, cost_bps=0.0)
    for sid, spec in S.items():
        W = pd.DataFrame(0.0, index=months, columns=tickers)
        meta = {}
        inception = next((t for t in months if t >= pd.Timestamp(spec["frozen_at"])), None) if spec.get("frozen_at") else months[0]
        for t in months:
            if inception is None or t < inception:
                continue                                    # strategy not yet constructible: no holdings, no returns
            df = panel["frames"][t]
            w, chosen = target_weights(df, spec["score"](df), spec["method"], model=spec.get("model", "v2"))
            if spec["macro"] and df.attrs.get("phase") == "Contraction":
                w = {k: v * config.RESEARCH_MODEL["exposure"]["risk_off_equity"] for k, v in w.items()}
            for k, v in w.items():
                W.at[t, k] = v
            sc = pd.to_numeric(spec["score"](df), errors="coerce")
            rk = sc.rank(ascending=False, method="first")
            meta[t] = {k: (int(rk[k]), round(float(sc[k]), 2)) for k in w}
        run = sp.execute(W, Pb, lag=0, cost_bps=0.0)
        live = [t for t in months[1:] if inception is not None and t > inception]
        out[sid] = {"label": spec["label"], "method": spec["method"], "macro": spec["macro"], "factors": spec.get("factors", []),
                    "selection_basis": spec.get("selection_basis"), "frozen_at": spec.get("frozen_at"),
                    "inception": str(inception.date()) if inception is not None else None,
                    "first_return_month": str(live[0].date()) if live else None, "conviction_inputs": spec.get("model", "v2"),
                    "model_version": "stock-v1 (partial reconstruction)" if sid.startswith("v1") else f"stock-v2 {config.STOCK_V2['version']}",
                    "W": W, "meta": meta, "run": run,
                    "attribution": sp.summarise_attr(sp.attribution(W, EW, Pb, run), pd.Index(live),
                                                     pd.Series({t: panel["frames"][t].attrs.get("phase") for t in months}))}
    return {"strategies": out, "ew": ew_run, "months": months, "tickers": tickers, "macro_available": macro_ok}


def holdings_rows(sid: str, bt: dict, D: dict) -> list:
    """One row per stock per monthly holding interval: [start, end, ticker, weight, rank, score, entry_close, exit_close,
    total_return, contribution]. Entry/exit prices are split-adjusted closes; return is total return (dividends)."""
    s = bt["strategies"][sid]
    W, months, tr, close = s["W"], bt["months"], D["tr"], D["close"]
    rows = []
    for i, t in enumerate(months[:-1]):
        nxt = months[i + 1]
        for tk, w in W.loc[t][W.loc[t] > 0].items():
            p0, p1 = tr.at[t, tk] if tk in tr else np.nan, tr.at[nxt, tk] if tk in tr else np.nan
            r = p1 / p0 - 1 if pd.notna(p0) and pd.notna(p1) else None
            rk, sc = s["meta"][t].get(tk, (None, None))
            c0 = close.at[t, tk] if tk in close else np.nan
            c1 = close.at[nxt, tk] if tk in close else np.nan
            rows.append([str(t.date()), str(nxt.date()), tk, round(float(w), 5), rk, sc, _r(c0), _r(c1),
                         None if r is None else round(float(r), 5), None if r is None else round(float(w * r), 6),
                         "exited at last price: no price on next rebalance" if r is None else None])
    return rows


def _r(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), 4)


def perf_stats(ret: pd.Series, rf: pd.Series | None = None, bench: pd.Series | None = None) -> dict:
    """Mirror of analysis.js rangeStats (same definitions), used for the report's full-period numbers."""
    r = ret.dropna()
    if len(r) < 2:
        return {"months": len(r)}
    f = (rf.reindex(r.index).fillna(0) if rf is not None else pd.Series(0.0, index=r.index))
    nav = (1 + r).cumprod()
    yrs = len(r) / 12
    ex = r - f
    vol = r.std(ddof=1) * np.sqrt(12)
    dn = ex[ex < 0]
    cagr = nav.iloc[-1] ** (1 / yrs) - 1
    mdd = float((nav / nav.cummax() - 1).min())
    out = {"months": len(r), "total_return": float(nav.iloc[-1] - 1), "cagr": float(cagr), "vol": float(vol),
           "sharpe": float(ex.mean() / ex.std(ddof=1) * np.sqrt(12)) if ex.std(ddof=1) > 0 else None,
           "sortino": float(ex.mean() * 12 / (np.sqrt((dn ** 2).sum() / len(ex)) * np.sqrt(12))) if len(dn) else None,
           "max_drawdown": mdd, "calmar": float(cagr / -mdd) if mdd < 0 else None, "win_rate": float((r > 0).mean())}
    if bench is not None:
        b = bench.reindex(r.index)
        ok = b.notna()
        if ok.sum() >= 36:
            be = (b - f)[ok]
            beta = float(np.cov(ex[ok], be)[0, 1] / be.var(ddof=1))
            out["beta"], out["alpha_annual"] = beta, float((ex[ok].mean() - beta * be.mean()) * 12)
        bn = (1 + b[ok]).cumprod()
        out["excess_cagr"] = float(cagr - (bn.iloc[-1] ** (12 / ok.sum()) - 1)) if ok.sum() else None
    return out


# ------------------------------------------------------------------ run and outputs
def run(D: dict, out_dir: Path | None = None, start: str | None = None, label: str = "real", registry: Path | None = None) -> dict:
    gen = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    panel = build_panel(D, start, progress=True)
    months = panel["months"]
    limitations = [
        f"Current-universe simulation: the {len(D['universe'])} stocks are today's universe. Firms delisted, acquired or bankrupt before today are "
        "absent, so results are biased upward (survivorship). Industry classifications are today's.",
        "stock-v1 is a partial reconstruction: forward P/E and analyst inputs have no history (SEC trailing earnings yield used; analyst factor dropped).",
        "Historical fundamentals: SEC Company Facts only (filing date + 1 day). Yahoo fields, analyst estimates and IFRS filers' provider data are excluded from historical scores.",
        "Market cap uses split-adjusted closes x point-in-time shares outstanding; missing where no dated share count exists.",
        ("Macro overlay and v1 regime factor: ALFRED first-release phase (point in time)." if D.get("ms") is not None else
         "Macro overlay and v1 regime factor skipped: no first-release macro data (FRED_API_KEY) in this run; never run on revised data."),
        NO_COSTS + " Turnover is reported but not charged.",
        "A held stock whose prices stop is exited at its last available price (delisting return unknown).",
    ]
    meta = {"generated": gen, "label": label, "code_version": rs._code_version(), "universe_size": len(D["universe"]),
            "months": [str(months[0].date()), str(months[-1].date())] if months else None, "n_months": len(months),
            "universe_type": "current-universe (survivorship-biased)", "costs": NO_COSTS, "limitations": limitations,
            "design": __doc__.split("FACTOR PROTOCOL")[1].strip()}
    if len(months) < 36:
        res = {"meta": meta | {"status": "insufficient", "reason": f"{len(months)} months of point-in-time panel (need >= 36)"}}
        return _write(res, None, None, out_dir, registry)
    log.info("factor research")
    attach_neutral(panel)
    fr = factor_research(panel, D["tr"])
    frozen = list(fr["frozen"]["factors"])                  # chosen on train + validation only; frozen from here on
    log.info("recommendation accuracy")
    acc = {m: accuracy(panel, D, m) for m in ("v2", "v1")}
    log.info("portfolio backtests")
    bt = run_backtests(panel, D, frozen, fr["frozen"]["frozen_at"])
    fr["frozen"]["holdout_evaluation"] = evaluate_frozen(panel, D, bt, fr)     # the single holdout evaluation
    res = {"meta": meta | {"status": "complete", "promising": frozen, "frozen_factors": frozen, "segments": fr["segments"],
                           "frozen": {k: v for k, v in fr["frozen"].items() if k != "holdout_evaluation"}},
           "factor_research": fr, "accuracy": acc}
    return _write(res, bt, D, out_dir, registry)


def evaluate_frozen(panel: dict, D: dict, bt: dict, fr: dict) -> dict:
    """Evaluate the frozen combination on the holdout exactly once (the factor set and weights were fixed at the end of
    validation and are not revisited). Validation-period results are shown beside it for contrast."""
    seg = {k: [pd.Timestamp(v[0]), pd.Timestamp(v[1])] for k, v in fr["segments"].items()}
    fz = fr["frozen"]["factors"]
    out = {"factors": fz, "evaluated_once": True,
           "note": "Holdout results are reported, never used to add or remove factors, change weights or alter the strategy."}
    if not fz:
        out["result"] = "no factor selected on train + validation: stock-v2 is the frozen model; nothing to evaluate"
        return out
    months = panel["months"]
    ho = [m for m in months if seg["holdout"][0] <= m <= seg["holdout"][1]]
    va = [m for m in months if seg["validation"][0] <= m <= seg["validation"][1]]
    comb = pd.DataFrame({t: combo(panel["frames"][t], fz) for t in months}).T
    v2 = stacked(panel, "v2")
    for name, mm in (("validation (selection period, in-sample IC only)", va), ("holdout (final, once)", ho)):
        r = {}
        for h in (1, PRIMARY_H):
            fwd = fwd_returns(D["tr"], months, h)
            mm_h = purge(mm, months, h) if name.startswith("validation") else mm
            r[f"ic_{h}m_frozen"] = _ic_stats(_ic_rows(comb.reindex(mm_h), fwd.reindex(mm_h)), h)
            r[f"ic_{h}m_v2"] = _ic_stats(_ic_rows(v2.reindex(mm_h), fwd.reindex(mm_h)), h)
        for meth in ("equal", "conviction"):
            a, b = bt["strategies"].get(f"v2+promising_{meth}"), bt["strategies"].get(f"v2_{meth}")
            if name.startswith("validation"):
                continue                                    # the frozen portfolio does not exist before its freeze date
            if a and b:
                idx = pd.DatetimeIndex(mm[1:])
                ra, rb = a["run"].net.where(a["run"].held).reindex(idx), b["run"].net.where(b["run"].held).reindex(idx)
                r[f"portfolio_{meth}"] = {"frozen": perf_stats(ra, D.get("rf")), "v2": perf_stats(rb, D.get("rf")),
                                          "mean_monthly_difference": float((ra - rb).mean()) if len(idx) else None}
        out[name] = r
    return out


def backtest_payload(bt: dict, D: dict, meta: dict) -> dict:
    months = bt["months"]
    idx = pd.DatetimeIndex(months)
    rf = D.get("rf")
    def series(s):
        return [None if (v is None or (isinstance(v, float) and math.isnan(v))) else round(float(v), 6) for v in s.reindex(idx).values]
    bench = {b: series(D["bench"][b].reindex(idx).pct_change(fill_method=None)) for b in ("SPY", "ACWI") if b in D.get("bench", {})}
    fx = D.get("fx")
    out = {"meta": meta, "months": [str(m.date()) for m in months], "benchmarks": bench,
           "names": {u["ticker"]: u.get("name") for u in D["universe"] if u.get("name")},
           "rf": series(rf.reindex(idx)) if rf is not None else None,
           "fx_cad_per_usd": series(fx.reindex(idx).ffill()) if fx is not None else None,
           "fields": ["start", "end", "ticker", "weight", "rank", "score", "entry_close", "exit_close", "total_return", "contribution", "note"],
           "strategies": {}}
    for sid, s in bt["strategies"].items():
        run_ = s["run"]
        out["strategies"][sid] = {"label": s["label"], "method": s["method"], "macro": s["macro"], "factors": s["factors"],
                                  "model_version": s["model_version"], "selection_basis": s.get("selection_basis"),
                                  "frozen_at": s.get("frozen_at"), "inception": s.get("inception"), "first_return_month": s.get("first_return_month"),
                                  "conviction_inputs": s.get("conviction_inputs"), "ret": series(run_.net.where(run_.held)),
                                  "turnover": series(run_.turnover.where(run_.held)), "exposure": series(run_.exposure.where(run_.held)),
                                  "holdings": holdings_rows(sid, bt, D), "attribution": s["attribution"],
                                  "stats_full": perf_stats(run_.net.where(run_.held), rf, D["bench"]["SPY"].reindex(idx).pct_change(fill_method=None) if "SPY" in D.get("bench", {}) else None)}
    return out


def _write(res, bt, D, out_dir, registry):
    from .history import clean, write_json_atomic
    res = clean(res)
    if out_dir is None:
        res["_backtest"] = backtest_payload(bt, D, res["meta"]) if bt else None
        return res
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out_dir / "stock_research.json", res)
    (out_dir / "stock_research.md").write_text(markdown(res))
    if bt:
        write_json_atomic(out_dir / "stock_backtest.json", clean(backtest_payload(bt, D, res["meta"])))
    stamp = res["meta"]["generated"].replace(":", "").replace("-", "")
    arch = out_dir / "runs" / f"{stamp}_stocks.json"
    if not arch.exists():
        write_json_atomic(arch, res)
    if registry:
        reg = json.loads(Path(registry).read_text()) if Path(registry).exists() else {"entries": []}
        reg["entries"].append({"run": res["meta"]["generated"], "label": "stocks", "stage": "stocks", "source": res["meta"]["label"],
                               "code_version": res["meta"]["code_version"], "n_configs": len(mt.EXPERIMENTAL) * len(HORIZONS),
                               "status": res["meta"]["status"], "candidate": None, "promote": False,
                               "classifications": {f: v["classification"]["class"] for f, v in (res.get("factor_research") or {}).get("factors", {}).items()}})
        reg["total_configurations_examined"] = sum(e.get("n_configs", 0) for e in reg["entries"])
        write_json_atomic(Path(registry), reg)
    return res


def markdown(r: dict) -> str:
    m = r["meta"]
    L = [f"# Stock research ({m['label']})", "", f"Generated {m['generated']} · code {m.get('code_version')} · status **{m['status']}** · "
         f"{m.get('n_months')} months {m.get('months')} · {m['universe_type']}", "", "## Limitations", ""] + [f"- {x}" for x in m["limitations"]]
    if m["status"] != "complete":
        return "\n".join(L + ["", f"Reason: {m.get('reason')}"]) + "\n"
    fr = r["factor_research"]
    L += ["", f"## Candidate factors (segments {fr['segments']}; Holm across {fr['n_tests']} validation tests; holdout columns are diagnostics only)", "",
          "| Factor | Class | Coverage | Val. IC 3m (t, Holm p) | Holdout IC 3m (p) | FM t holdout | Spread holdout /yr |", "|---|---|---|---|---|---|---|"]
    f2 = lambda x, d=3: "–" if x is None else f"{x:.{d}f}"  # noqa: E731
    for f, v in fr["factors"].items():
        h = v["horizons"].get("3") or v["horizons"].get(3)
        L.append(f"| {v['label']} | **{v['classification']['class']}** | {f2(v['coverage'], 2)} | {f2(h['validation'].get('mean_ic'))} "
                 f"({f2(h['validation'].get('t_hac'), 1)}, {f2(h['validation'].get('p_holm'), 2)}) | {f2(h['holdout'].get('mean_ic'))} ({f2(h['holdout'].get('p'), 2)}) | "
                 f"{f2(h['fama_macbeth']['holdout'].get('t_hac'), 1)} | {f2(h['spread_annual']['holdout'])} |")
    fz = fr["frozen"]
    L += ["", f"## Frozen combination (selected on {fz['selected_using'][0]}..{fz['selected_using'][1]}, frozen {fz['frozen_at']})", "",
          f"Factors: {', '.join(fz['factors']) or 'none (stock-v2 unchanged)'}; weight {fz['weight_each']:.0%} each; {fz['normalisation']}. Rule: {fz['rule']}."]
    he = fz.get("holdout_evaluation") or {}
    for name in ("validation (selection period, in-sample IC only)", "holdout (final, once)"):
        x = he.get(name)
        if x:
            L.append(f"- {name}: 3m IC frozen {f2((x.get('ic_3m_frozen') or {}).get('mean_ic'))} vs stock-v2 {f2((x.get('ic_3m_v2') or {}).get('mean_ic'))}")
    if he.get("result"):
        L.append(f"- {he['result']}")
    L += ["", "## Industry-neutral vs global normalisation (validation mean IC)", "", "| Factor | 1m neutral / global | 3m neutral / global | Material? |", "|---|---|---|---|"]
    for f, v in fr["factors"].items():
        c = v["neutral_vs_global"]
        g = lambda h: c.get(str(h)) or c.get(h) or {}  # noqa: E731
        L.append(f"| {v['label']} | {f2(g(1).get('ic_neutral'))} / {f2(g(1).get('ic_global'))} | {f2(g(3).get('ic_neutral'))} / {f2(g(3).get('ic_global'))} | "
                 f"{'yes' if any((g(h).get('material')) for h in HORIZONS) else 'no'} |")
    acq = (fr["factors"].get("asset_growth") or {}).get("acquisition_sensitivity")
    if acq:
        L += ["", f"## Asset growth: acquisition sensitivity ({acq['flagged_share']:.1%} of observations flagged; diagnostic only)", "",
              "| Horizon | IC all (t) | IC ex-acquisitions (t) | Spread difference /yr | Material? |", "|---|---|---|---|---|"]
        for h, d in acq["difference"].items():
            L.append(f"| {h}m | {f2(d['ic_all'])} ({f2(d['t_all'], 1)}) | {f2(d['ic_ex_acquisitions'])} ({f2(d['t_ex_acquisitions'], 1)}) | "
                     f"{f2(d['spread_difference'])} | {'yes' if d['material'] else 'no' if d['material'] is not None else '–'} |")
        L.append(f"Coverage: all {acq['all_observations']['coverage']:.0%}, excluding acquisitions {acq['excluding_acquisitions']['coverage']:.0%}.")
    L += ["", "## Recommendation accuracy (top 10 each month, completed horizons only)", "", "| Model | Horizon | Recs | Mean | Median | Hit rate | Excess vs SPY (t) | Rank IC |", "|---|---|---|---|---|---|---|---|"]
    for mod, a in r["accuracy"].items():
        for h, x in a["horizons"].items():
            e = x.get("excess_vs_SPY") or {}
            ic = a["rank_ic"].get(h) or {}
            L.append(f"| {mod} | {h}m | {x['recommendations']} | {f2(x.get('mean'))} | {f2(x.get('median'))} | {f2(x.get('hit_rate'), 2)} | "
                     f"{f2(e.get('mean'))} ({f2(e.get('t_hac'), 1)}) | {f2(ic.get('mean_ic'))} |")
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ data (GitHub Actions only: Yahoo, SEC, FRED)
def month_end(d: pd.DataFrame, last_day) -> pd.DataFrame:
    """Month-end values; an incomplete final month (data stop before its last business day) is dropped, so a
    partial month is never labelled as a month-end."""
    m = d.resample("ME").last()
    if len(m) and pd.Timestamp(last_day) < pd.offsets.BMonthEnd().rollforward(m.index[-1].replace(day=1)):
        m = m.iloc[:-1]
    return m


def fetch_dataset(cache: Path, history_dir: Path, start: str = "2009-01-01") -> dict:
    """Downloads prices (split-adjusted close, total-return close, split events) for the universe and SPY/ACWI, SEC
    Company Facts (merged with the append-only archive), CAD/USD and 3-month T-bill from FRED, and ALFRED first-release
    macro when FRED_API_KEY is set. Raw downloads stay in the cache; nothing third-party is committed."""
    import yfinance as yf
    from . import fetchers, financials, history
    from . import research_data as rd
    uni = [{"ticker": t, "sector": s} for s, ts in config.UNIVERSE.items() for t in ts]
    tickers = [u["ticker"] for u in uni] + ["SPY", "ACWI"]
    frames = {"Adj Close": [], "Close": [], "Stock Splits": []}
    for i in range(0, len(tickers), 60):
        df = yf.download(tickers[i:i + 60], start=start, auto_adjust=False, actions=True, progress=False, threads=True, group_by="column")
        for k in frames:
            if k in df:
                frames[k].append(df[k])
    adj, close, spl = (pd.concat(frames[k], axis=1) for k in ("Adj Close", "Close", "Stock Splits"))
    last_day = adj.dropna(how="all").index.max()
    tr, cl = month_end(adj, last_day), month_end(close, last_day)
    splits = {t: [(str(d.date()), float(v)) for d, v in spl[t].items() if v and v > 0] for t in spl.columns if t in spl}
    fund = fetchers.fetch_fundamentals([u["ticker"] for u in uni])
    for u in uni:
        f = fund.get(u["ticker"]) or {}
        u["industry"], u["country"], u["name"] = f.get("industry"), f.get("country"), f.get("shortName")
    sec = fetchers.fetch_sec([u["ticker"] for u in uni])
    arch = history.read_json(Path(history_dir) / "fundamentals.json", {}).get("companies", {})
    hist = {}
    for u in uni:
        t = u["ticker"]
        new = ((sec.get(t) or {}).get("financials") or {})
        hist[t] = financials.merge_history((arch.get(t) or {}).get("history"), new.get("history") if new.get("status") == "ok" else None)
    def fred(sid):
        r = fetchers._get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": sid, "cosd": start})
        if not r:
            return None
        import io
        d = pd.read_csv(io.StringIO(r.text))
        s = pd.to_numeric(d.set_index(d.columns[0])[d.columns[1]].replace(".", None), errors="coerce").dropna()
        s.index = pd.to_datetime(s.index)
        return s.resample("ME").last()
    fx, tb = fred("DEXCAUS"), fred("TB3MS")
    ms = None
    mm = rd.load_macro(cache, tr.index, tr.index.to_period("M"))
    if mm:
        gy, iy = mm
        ms = rd.macro_state(gy, iy)
    ucols = [u["ticker"] for u in uni]
    return {"universe": uni, "tr": tr.reindex(columns=ucols), "close": cl.reindex(columns=ucols), "splits": splits, "histories": hist,
            "bench": {b: tr[b] for b in ("SPY", "ACWI") if b in tr}, "fx": fx, "rf": (tb / 1200).reindex(tr.index).ffill() if tb is not None else None,
            "ms": ms}


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description="Phase 6A stock research (research only; never changes production scores)")
    ap.add_argument("--start", default="2011-01-01", help="first month of the panel (SEC XBRL history begins around 2009-2011)")
    ap.add_argument("--cache", type=Path, default=Path("research/cache"))
    ap.add_argument("--history-dir", type=Path, default=Path("docs/history"))
    ap.add_argument("--out", type=Path, default=Path("docs/research"))
    a = ap.parse_args(argv)
    D = fetch_dataset(a.cache, a.history_dir, "2009-01-01")
    res = run(D, a.out, a.start, "real", a.out / "registry.json")
    log.info("stock research: %s", res["meta"]["status"])


if __name__ == "__main__":
    main()
