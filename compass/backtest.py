"""Strategy backtester: reconstructed and archived Macro Compass portfolios vs passive benchmarks.

MODE B, RECONSTRUCTION. At each signal date t (last trading day of the month or quarter):
  * prices: only closes on or before t (the existing scoring functions run on px.loc[:t]);
  * cycle phases: OECD CLI months whose month end + 45 days <= t, from TODAY'S REVISED vintage;
  * IMF forecasts: not available point-in-time, so country growth / inflation / labour factors are dropped
    and country scores rest on leading indicators + equity market only (weights re-normalised);
  * no inflation overlay (no point-in-time inflation direction), no geographic-revenue component;
  * country-ETF sector weights used for opportunity eligibility are today's (look-ahead, flagged).
  The same recommendation and portfolio code as the live site then ranks and sizes positions.
MODE A, ARCHIVED. Portfolio weights stored in docs/history snapshots on each date, replayed unchanged.

EXECUTION. Signals use the close of t; trades execute at the close of the next trading day (t+1), so no
return earned on or before the trade day is credited. Holdings then drift with prices until the next
rebalance. Trades below the rebalance band are skipped. Costs = turnover x cost_bps, charged at execution.
Uninvested weight earns the 3-month T-bill rate (FRED DTB3) when available, else 0.
Prices are Yahoo adjusted closes (dividends and splits reinvested), all USD-listed, so returns are USD total
returns; a CAD view converts with FRED DEXCAUS. Results are deterministic for the same inputs.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import config, portfolio, recommend, scoring
from .history import read_json, unpack  # noqa: F401  (unpack re-exported for callers)


# ------------------------------------------------------------------ point-in-time inputs
def signal_dates(index: pd.DatetimeIndex, freq: str) -> list[pd.Timestamp]:
    s = index.to_series()
    rule = "Q" if freq == "quarterly" else "M"
    return [pd.Timestamp(x) for x in s.groupby(index.to_period(rule)).max()]


def cli_as_of(cli: dict, t: pd.Timestamp, lag_days: int) -> dict:
    out = {}
    for iso, s in (cli or {}).items():
        s = s.dropna()
        if not len(s):
            continue
        ends = s.index.to_timestamp(how="end").normalize()
        keep = s[(ends + pd.Timedelta(days=lag_days)) <= t]
        if len(keep):
            out[iso] = keep
    return out


def signals_at(t, px: pd.DataFrame, cli: dict, sector_weights: dict | None = None) -> dict:
    """Recommendations as they could have been computed at the close of t."""
    t = pd.Timestamp(t)
    p = px.loc[:t]
    c = cli_as_of(cli, t, config.BACKTEST["cli_publication_lag_days"])
    cdf, regime = scoring.score_countries({}, c, p, {}, t.year)
    # reconstruction: phase tilts only (no point-in-time inflation direction)
    glob = {}
    others = [scoring.sector_tilts(ph, 0) for iso, ph in cdf.phase.items() if iso != "USA" and ph]
    us = scoring.sector_tilts(cdf.loc["USA", "phase"], 0) if "USA" in cdf.index else {}
    for code, _, _ in config.SECTORS:
        glob[code] = 0.6 * us.get(code, 0) + 0.4 * (np.mean([o[code] for o in others]) if others else 0)
    cdf["tilts"] = [scoring.sector_tilts(ph, 0) for ph in cdf.phase]
    cdf["infl_dir"] = 0
    idf = scoring.score_industries(p, glob, 0)
    phase_cov = float(cdf.phase.notna().mean())
    recs = recommend.industry_recs(idf, None, phase_cov, 0)
    opps = recommend.opportunities(cdf, idf, p, recs, None, sector_weights)
    sdf = scoring.score_sectors(p, glob)
    return {"date": str(t.date()), "industry": [{**r, "proxy": r["etf"], "id": r["etf"], "label": r["name"]} for r in recs[:10]],
            "geo": [o for o in opps if o["top10"]], "phases": {k: v for k, v in cdf.phase.items() if v},
            "us_phase": cdf.phase.get("USA"),
            # full reconstructed cross-section, kept for score history and removal reasons
            "scores": {"industries": _sc(idf.score), "countries": _sc(cdf.score), "sectors": _sc(sdf.score)},
            "ranks": {"industry": {r["etf"]: [i + 1, _r(r.get("score"))] for i, r in enumerate(recs)},
                      "geo": {o["proxy"]: [i + 1, _r(o.get("score"))] for i, o in enumerate(opps)}}}


def _r(v):
    return None if v is None or pd.isna(v) else round(float(v), 2)


def _sc(s: pd.Series) -> dict:
    return {k: _r(v) for k, v in s.items()}


# ------------------------------------------------------------------ simulation core
def simulate(px: pd.DataFrame, targets: list[tuple], rf_daily: pd.Series | None = None,
             cost_bps: float | None = None, band: float | None = None, lag: int | None = None,
             end: pd.Timestamp | None = None) -> dict:
    """targets: [(signal_date, {ticker: weight}, info)] in date order. Returns NAV and per-period records."""
    cost_bps = config.BACKTEST["cost_bps"] if cost_bps is None else cost_bps
    band = config.PORTFOLIO["rebalance_band"] if band is None else band
    lag = config.BACKTEST["execution_lag_days"] if lag is None else lag
    idx = px.index if end is None else px.index[px.index <= end]
    pos = {d: i for i, d in enumerate(idx)}
    execs = []
    for sd, w, info in targets:
        i = idx.searchsorted(pd.Timestamp(sd), side="right") - 1 + lag     # first close strictly after signal (lag 1)
        if 0 <= i < len(idx) and idx[i] > pd.Timestamp(sd):
            execs.append((idx[i], sd, w, info))
    if not execs:
        return {"dates": [], "nav": [], "periods": []}
    lvl = px.reindex(idx)
    rets = lvl.pct_change(fill_method=None)

    def _px(k, d):
        v = lvl.at[d, k] if k in lvl.columns else np.nan
        return None if pd.isna(v) else round(float(v), 4)
    rf = (rf_daily.reindex(idx).ffill().fillna(0.0) if rf_daily is not None else pd.Series(0.0, index=idx))
    start = pos[execs[0][0]]
    nav, cur, out_dates, out_nav, periods = 1.0, {}, [], [], []
    ex_map = {e[0]: e for e in execs}
    per = None
    for i in range(start, len(idx)):
        d = idx[i]
        if i > start:                                             # returns accrue from the day after execution
            r = rets.iloc[i]
            cash_w = 1 - sum(cur.values())
            day = sum(w * (0.0 if pd.isna(r.get(k)) else r.get(k)) for k, w in cur.items()) + cash_w * rf.iloc[i]
            for k in cur:
                rk = r.get(k)
                rk = 0.0 if pd.isna(rk) else rk
                per["contrib"][k] = per["contrib"].get(k, 0.0) + cur[k] * rk * per["nav_scale"]
            nav *= 1 + day
            per["nav_scale"] = nav / per["nav0"]
            cur = {k: w * (1 + (0.0 if pd.isna(r.get(k)) else r.get(k))) / (1 + day) for k, w in cur.items()}
        if d in ex_map:
            _, sd, tgt, info = ex_map[d]
            if per is not None:
                per["end"] = str(d.date())
                per["ret"] = nav / per["nav0"] - 1
                per["px"] = {k: [v, _px(k, d)] for k, v in per["px"].items()}
                periods.append(per)
            new, turnover = dict(cur), 0.0
            for k in set(cur) | set(tgt):
                delta = tgt.get(k, 0.0) - cur.get(k, 0.0)
                if abs(delta) >= band or (tgt.get(k, 0.0) == 0 and cur.get(k, 0.0) > 0):
                    new[k] = tgt.get(k, 0.0)
                    turnover += abs(delta)
            new = {k: v for k, v in new.items() if v > 1e-9}
            cost = turnover * cost_bps / 1e4
            nav_pre = nav
            nav *= 1 - cost                                      # period return is net of its entry cost
            cur = new
            per = {"signal": str(pd.Timestamp(sd).date()), "start": str(d.date()), "nav0": nav_pre, "nav_scale": nav / nav_pre,
                   "weights": {k: round(v, 6) for k, v in cur.items()}, "turnover": round(turnover, 6),
                   "cost": round(cost, 8), "contrib": {}, "info": info, "px": {k: _px(k, d) for k in cur}}
        out_dates.append(str(d.date()))
        out_nav.append(nav)
    if per is not None:
        per["end"] = out_dates[-1]
        per["ret"] = nav / per["nav0"] - 1
        per["px"] = {k: [v, _px(k, idx[-1])] for k, v in per["px"].items()}
        per["open"] = True
        periods.append(per)
    for p_ in periods:
        p_.pop("nav0", None)
        p_.pop("nav_scale", None)
        p_["contrib"] = {k: round(v, 6) for k, v in p_["contrib"].items()}
        p_["ret"] = round(p_["ret"], 6)
    return {"dates": out_dates, "nav": [round(v, 6) for v in out_nav], "periods": periods}


def buy_and_hold(px: pd.DataFrame, ticker: str, dates: list[str]) -> list[float] | None:
    if ticker not in px.columns or not dates:
        return None
    s = px[ticker].reindex(pd.DatetimeIndex(dates)).ffill()
    if pd.isna(s.iloc[0]):
        return None
    return [round(float(v / s.iloc[0]), 6) for v in s.values]


# ------------------------------------------------------------------ metrics (mirrored in the UI for windows)
def metrics(nav: list[float], dates: list[str], bench: list[float] | None = None, rf_annual: float = 0.0) -> dict:
    if len(nav) < 2:
        return {}
    s = pd.Series(nav, index=pd.DatetimeIndex(dates))
    r = s.pct_change().dropna()
    years = (s.index[-1] - s.index[0]).days / 365.25
    tot = s.iloc[-1] / s.iloc[0] - 1
    cagr = (1 + tot) ** (1 / years) - 1 if years > 0 else None
    vol = float(r.std(ddof=1) * math.sqrt(252)) if len(r) > 2 else None
    dd = float((s / s.cummax() - 1).min())
    out = {"total_return": round(tot, 6), "cagr": None if cagr is None else round(cagr, 6), "volatility": None if vol is None else round(vol, 6),
           "sharpe": round((cagr - rf_annual) / vol, 4) if (cagr is not None and vol) else None, "max_drawdown": round(dd, 6),
           "years": round(years, 3)}
    if bench:
        b = pd.Series(bench, index=s.index)
        btot = b.iloc[-1] / b.iloc[0] - 1
        bcagr = (1 + btot) ** (1 / years) - 1 if years > 0 else None
        out.update(bench_total=round(btot, 6), excess_cagr=None if (cagr is None or bcagr is None) else round(cagr - bcagr, 6))
    return out


# ------------------------------------------------------------------ full run for the site
def run_all(px: pd.DataFrame, cli: dict, fred: dict | None = None, sector_weights: dict | None = None,
            history_dir=None) -> dict:
    B = config.BACKTEST
    fred = fred or {}
    px = px.sort_index()
    rf_ann = fred.get("DTB3")
    rf_daily = (rf_ann / 100 / 252) if rf_ann is not None else None
    # first usable signal: 12 months + 1 day of history (momentum) and 200 days for trend
    month_ends = signal_dates(px.index, "monthly")
    usable = [t for t in month_ends if len(px.loc[:t]) > scoring.TD_12M + 1]
    sig = {str(pd.Timestamp(t).date()): signals_at(t, px, cli, sector_weights) for t in usable[:-1] or []}
    q_ends = {str(pd.Timestamp(t).date()) for t in signal_dates(px.index, "quarterly")}
    runs = {}
    G = B["grid"]
    for u in G["universe"]:
        for n in G["top"]:
            for m in G["weighting"]:
                for f in G["rebalance"]:
                    tg = []
                    for d, sgl in sig.items():
                        if f == "quarterly" and d not in q_ends:
                            continue
                        pf = portfolio.build(sgl[u][:n], n, m)
                        info = {p["proxy"]: [p["label"], p.get("iso3"), p.get("sector"), p.get("score"), p.get("conviction")]
                                for p in pf["positions"]}
                        tg.append((d, portfolio.weights(pf), {"pos": info, "cash": pf["cash"], "us_phase": sgl["us_phase"], "n": n,
                                                              "ranks": {k: v for k, v in sgl["ranks"][u].items() if v[0] <= 2 * n}}))
                    runs[f"{u}-{n}-{m}-{f}"] = simulate(px, tg, rf_daily)
    dates = max((r["dates"] for r in runs.values()), key=len, default=[])
    benches = {b: buy_and_hold(px, b, dates) for b in B["benchmarks"]}
    # passive comparison: equal-weight basket of all 24 industry ETFs, monthly, same costs
    ew_t = [(d, {etf: 1 / len(config.INDUSTRIES) for _, etf, _, _ in config.INDUSTRIES if etf in px.columns
                 and pd.notna(px[etf].loc[:d].iloc[-1] if len(px[etf].loc[:d]) else np.nan)}, {}) for d in sig]
    ew = simulate(px, ew_t, rf_daily)
    benches["EW-INDUSTRIES"] = ew["nav"] if ew["dates"] == dates else (
        [None] * (len(dates) - len(ew["nav"])) + ew["nav"] if ew["nav"] else None)
    for k, r in runs.items():
        n_ = len(r["nav"])
        r["nav"] = [None] * (len(dates) - n_) + r["nav"]
        spy = benches.get("SPY")
        r["summary"] = metrics(r["nav"][-n_:], dates[-n_:], [v / spy[-n_] for v in spy[-n_:]] if spy and n_ else None) if n_ else {}
    rf_idx = None
    if rf_daily is not None and dates:
        rr = rf_daily.reindex(pd.DatetimeIndex(dates)).ffill().fillna(0.0)
        rf_idx = [round(v, 6) for v in (1 + rr).cumprod().values]
    fx = fred.get("DEXCAUS")
    fx_ser = [None if pd.isna(v) else round(float(v), 5) for v in fx.reindex(pd.DatetimeIndex(dates)).ffill().values] if (fx is not None and dates) else None
    archived = archived_track(px, history_dir, rf_daily) if history_dir else {"periods": 0, "note": "no archive directory"}
    first_sig = next(iter(sig), None)
    sh_dates = list(sig)
    score_history = {"basis": "reconstructed", "dates": sh_dates,
                     "note": ("Month-end scores recomputed with information available at each date: prices, and OECD leading indicators "
                              "(today's revised vintage) lagged 45 days. No IMF forecasts, so country levels are not comparable with "
                              "the published composite; use for direction and ranking, not level.")}
    for grp in ("industries", "countries", "sectors"):
        keys = sorted({k for v in sig.values() for k in v["scores"][grp]})
        score_history[grp] = {k: [sig[d]["scores"][grp].get(k) for d in sh_dates] for k in keys}
    return {
        "meta": {"mode": "reconstruction", "price_start": str(px.index[0].date()) if len(px) else None,
                 "price_end": str(px.index[-1].date()) if len(px) else None, "first_signal": first_sig,
                 "first_trade": dates[0] if dates else None, "signals": len(sig),
                 "assumptions": {"execution": f"signal at close t, trade at close t+{B['execution_lag_days']}",
                                 "cost_bps_one_way": B["cost_bps"], "rebalance_band": config.PORTFOLIO["rebalance_band"],
                                 "cash_rate": "FRED DTB3" if rf_daily is not None else "none (0%)",
                                 "prices": "Yahoo adjusted closes (total return, USD)",
                                 "cli_publication_lag_days": B["cli_publication_lag_days"]},
                 "limitations": [
                     "Reconstructed signals, not recommendations the site actually published.",
                     "No point-in-time IMF forecasts: country scores use leading indicators and equity markets only.",
                     "OECD leading indicators are today's revised vintage (publication lag applied, revisions not undone).",
                     "No inflation overlay and no geographic-revenue component in reconstructed signals.",
                     "Country-ETF sector weights (opportunity eligibility) are today's, not historical.",
                     "Universe fixed to today's ETF list (survivorship): ETFs without prices on a date are skipped."],
                 "method": __doc__.strip()},
        "dates": dates, "benchmarks": benches, "cash_index": rf_idx, "fx_cad_per_usd": fx_ser,
        "runs": {k: {"nav": v["nav"], "periods": v["periods"], "summary": v["summary"]} for k, v in runs.items()},
        "archived": archived, "score_history": score_history}


def archived_track(px: pd.DataFrame, history_dir, rf_daily=None) -> dict:
    """Replay portfolio weights recorded in archived snapshots (first snapshot of each month/quarter)."""
    from pathlib import Path
    idx = read_json(Path(history_dir) / "index.json", {})
    dates = sorted(idx.get("dates", []))
    if not dates:
        return {"periods": 0, "first": None, "note": "no archived snapshots yet"}
    snaps = {}
    for d in dates:
        s = read_json(Path(history_dir) / f"snapshots/{d[:4]}/{d}.json", None)
        if s and s.get("portfolios"):
            snaps[d] = s["portfolios"]
    if not snaps:
        return {"periods": 0, "first": dates[0], "note": "snapshots predate archived portfolios"}
    out = {}
    for f in config.BACKTEST["grid"]["rebalance"]:
        firsts = {}
        for d in snaps:
            key = d[:7] if f == "monthly" else f"{d[:4]}Q{(int(d[5:7]) - 1) // 3 + 1}"
            firsts.setdefault(key, d)
        for name in next(iter(snaps.values())):
            tg = [(d, snaps[d][name]["w"], {}) for d in sorted(firsts.values()) if name in snaps[d]]
            res = simulate(px, tg, rf_daily)
            if res["dates"]:
                out[f"{name}-{f}"] = {"dates": res["dates"], "nav": res["nav"], "periods": res["periods"]}
    n = max((len(v["periods"]) for v in out.values()), default=0)
    return {"periods": n, "first": min(snaps), "runs": out,
            "note": "Genuine archived recommendations, replayed with the same execution assumptions."}
