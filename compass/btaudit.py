"""Backtest audit and robustness toolkit (Phase 6B Part 1 and Part 6).

* `risk_metrics`: CAGR, volatility, Sharpe, max drawdown, expected shortfall, longest underwater spell and recovery time.
* `cost_runs`: gross / 10 bp / higher-cost versions of a strategy from its gross returns and turnover.
* `simulate_pit`: monthly portfolio simulation over a point-in-time universe with explicit delisting handling and a
  delisting-assumption sensitivity (last price, -30 %, -100 %).
* `extend_with_proxy`: an ETF's actual history extended backwards by a labelled proxy segment; never spliced silently.
* `audit_ci`: audit of a country/industry ETF run from docs/backtest.json over a window (concentration, drawdowns,
  cash, currency, turnover, costs reconciled to turnover x cost rate, largest contributions).
* `walk_forward` and `PROSPECTIVE`: rolling fit/test splits and the prospective-validation register.

Nothing here alters archived results; every function returns new numbers derived from its inputs.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

DELISTING_MODES = {"last_price": 0.0, "minus_30": -0.30, "minus_100": -1.0}
# Shumway (1997): performance-related NYSE/AMEX delistings average about -30 %; -100 % is the worst case.


# ------------------------------------------------------------------ metrics
def drawdown_stats(ret: pd.Series) -> dict:
    nav = (1 + ret.fillna(0)).cumprod()
    peak = nav.cummax()
    dd = nav / peak - 1
    trough = dd.idxmin() if len(dd) else None
    under, longest, cur = dd < 0, 0, 0
    for u in under:
        cur = cur + 1 if u else 0
        longest = max(longest, cur)
    rec = None
    if trough is not None and dd.min() < 0:
        pk_date = nav.loc[:trough].idxmax()
        after = nav.loc[trough:]
        hit = after[after >= nav.loc[pk_date]]
        rec = {"peak": str(pk_date.date()), "trough": str(trough.date()),
               "recovered": str(hit.index[0].date()) if len(hit) else None,
               "periods_to_recover": int(len(nav.loc[trough:hit.index[0]]) - 1) if len(hit) else None}
    return {"max_drawdown": float(dd.min()) if len(dd) else None, "longest_underwater_periods": longest, "max_drawdown_episode": rec}


def risk_metrics(ret: pd.Series, periods: int = 12, rf: pd.Series | None = None, alpha: float = 0.05) -> dict:
    r = ret.dropna()
    n = len(r)
    if n < 2:
        return {"periods": n}
    nav = float((1 + r).prod())
    ex = r - (rf.reindex(r.index).fillna(0) if rf is not None else 0)
    q = r.quantile(alpha)
    tail = r[r <= q]
    return {"periods": n, "total_return": nav - 1, "cagr": nav ** (periods / n) - 1, "vol": float(r.std(ddof=1) * math.sqrt(periods)),
            "sharpe": float(ex.mean() / ex.std(ddof=1) * math.sqrt(periods)) if ex.std(ddof=1) > 0 else None,
            "var_95": float(q), "expected_shortfall_95": float(tail.mean()) if len(tail) else None,
            "worst_period": float(r.min()), "best_period": float(r.max()), "hit_rate": float((r > 0).mean()), **drawdown_stats(r)}


def cost_runs(gross: pd.Series, turnover: pd.Series, bps=(0.0, 10.0, 25.0, 50.0), periods: int = 12) -> dict:
    """Net return per period = gross - turnover x cost (turnover = sum |dw|, i.e. traded notional / NAV)."""
    to = turnover.reindex(gross.index).fillna(0.0)
    out = {}
    for b in bps:
        net = gross - to * b / 1e4
        out[f"{b:g}bp"] = risk_metrics(net, periods) | {"cost_drag_total": float((to * b / 1e4).sum())}
    out["break_even_bps"] = _break_even(gross, to, periods)
    return out


def _break_even(gross, to, periods, bench_cagr: float = 0.0):
    """Cost (bp per unit turnover) at which CAGR falls to zero; None if turnover is nil."""
    if to.sum() <= 0:
        return None
    lo, hi = 0.0, 5000.0
    def f(b):
        nav = float((1 + gross - to * b / 1e4).clip(lower=-1).prod())
        return (nav ** (periods / len(gross)) - 1 if nav > 0 else -1.0) - bench_cagr
    if f(lo) <= 0:
        return 0.0
    if f(hi) > 0:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
    return round(lo, 1)


# ------------------------------------------------------------------ point-in-time simulation with delistings
def simulate_pit(weights: dict[str, dict[str, float]], returns: pd.DataFrame, delist: dict[str, tuple[str, float | None]],
                 mode: str = "minus_30", cost_bps: float = 10.0) -> dict:
    """weights: {rebalance date: {ticker: w}} formed with information up to that date; returns: period simple returns
    (row = period ending on that date; NaN = no price). delist: {ticker: (last_date, provider delisting return or None)}.
    In the period a holding delists it earns the provider's delisting return if known, else the `mode` assumption; its
    weight then sits in cash (0 return) until the next rebalance. A missing return for a live holding raises: it is
    never treated as zero."""
    if mode not in DELISTING_MODES:
        raise ValueError(mode)
    dates = list(returns.index)
    rebal = sorted(pd.Timestamp(d) for d in weights)
    out, to_list, cur, events = [], [], {}, []
    for i, d in enumerate(dates):
        if i == 0:
            continue
        prev = dates[i - 1]
        if prev in rebal:
            tgt = weights[str(prev.date())] if str(prev.date()) in weights else weights[prev]
            for t in tgt:
                if t in delist and pd.Timestamp(delist[t][0]) <= prev:
                    raise ValueError(f"{t} held at {prev.date()} after delisting {delist[t][0]}: universe not point in time")
            to = sum(abs(tgt.get(t, 0) - cur.get(t, 0)) for t in set(tgt) | set(cur))
            cur = dict(tgt)
        else:
            to = 0.0
        r, nxt = 0.0, {}
        for t, w in cur.items():
            if t == "_cash":
                nxt[t] = w
                continue
            if t in delist and prev < pd.Timestamp(delist[t][0]) <= d:
                dr = delist[t][1] if delist[t][1] is not None else DELISTING_MODES[mode]
                x = returns.at[d, t] if t in returns and pd.notna(returns.at[d, t]) else 0.0   # return up to last trade
                rt = (1 + x) * (1 + dr) - 1
                events.append({"ticker": t, "date": str(d.date()), "return_used": rt, "source": "provider" if delist[t][1] is not None else mode})
                r += w * rt
                nxt["_cash"] = nxt.get("_cash", 0) + w * (1 + rt)
                continue
            x = returns.at[d, t] if t in returns else np.nan
            if pd.isna(x):
                raise ValueError(f"missing return for live holding {t} in period ending {d.date()}")
            r += w * x
            nxt[t] = w * (1 + x)
        gross = r
        r -= to * cost_bps / 1e4
        tot = sum(nxt.values())
        cur = {k: v / tot for k, v in nxt.items()} if tot > 0 else {}
        out.append((d, r, gross, to))
    s = pd.DataFrame(out, columns=["date", "net", "gross", "turnover"]).set_index("date")
    return {"returns": s, "metrics": risk_metrics(s["net"]), "delisting_events": events, "mode": mode}


def delisting_sensitivity(weights, returns, delist, cost_bps: float = 10.0) -> dict:
    return {m: simulate_pit(weights, returns, delist, m, cost_bps)["metrics"] for m in DELISTING_MODES}


def lookahead_check(signal_dates: list, info_dates: dict[str, list]) -> list[str]:
    """Every input used for a signal must be dated strictly before the signal date. info_dates: {signal date:
    [dates of the observations it used]}. Returns violations."""
    bad = []
    for s in signal_dates:
        for d in info_dates.get(s, []):
            if d is None or str(d) >= str(s):
                bad.append(f"signal {s} used information dated {d}")
    return bad


# ------------------------------------------------------------------ ETF actual vs proxy-extended
def extend_with_proxy(actual: pd.Series, proxy: pd.Series, proxy_name: str, min_overlap: int = 24, min_corr: float = 0.9) -> dict:
    """Return series = proxy returns before the ETF's first actual return, actual returns after; each row labelled.
    The proxy is accepted only if it tracked the ETF over the overlap (correlation and tracking error reported).
    Statistics are always reported separately for the actual segment."""
    a, p = actual.dropna(), proxy.dropna()
    ov = pd.concat([a, p], axis=1, join="inner").dropna()
    if len(ov) < min_overlap:
        return {"status": "rejected", "reason": f"overlap {len(ov)} < {min_overlap} periods", "actual_only": risk_metrics(a)}
    corr = float(ov.iloc[:, 0].corr(ov.iloc[:, 1]))
    te = float((ov.iloc[:, 0] - ov.iloc[:, 1]).std(ddof=1) * math.sqrt(12))
    if corr < min_corr:
        return {"status": "rejected", "reason": f"overlap correlation {corr:.2f} < {min_corr}", "corr": corr, "tracking_error": te,
                "actual_only": risk_metrics(a)}
    first = a.index[0]
    pre = p[p.index < first]
    ser = pd.concat([pre, a])
    src = pd.Series(["proxy:" + proxy_name] * len(pre) + ["actual"] * len(a), index=ser.index)
    return {"status": "extended", "returns": ser, "source": src, "first_actual": str(first.date()), "corr": corr, "tracking_error": te,
            "proxy_periods": len(pre), "actual_only": risk_metrics(a), "proxy_segment": risk_metrics(pre) if len(pre) > 1 else None,
            "combined": risk_metrics(ser), "label": f"{len(pre)} proxy periods ({proxy_name}) + {len(a)} actual ETF periods; not investable before {first.date()}"}


# ------------------------------------------------------------------ walk-forward / prospective
def walk_forward(dates: list, train: int, test: int, step: int | None = None, embargo: int = 0) -> list[dict]:
    step = step or test
    out, i = [], train
    while i + embargo + test <= len(dates):
        out.append({"train": (dates[i - train], dates[i - 1]), "test": (dates[i + embargo], dates[i + embargo + test - 1])})
        i += step
    return out


PROSPECTIVE = {
    "used_periods": [("2011-01", "2022-12", "development and validation (Phase 6A)"), ("2023-01", "2026-11", "holdout, now consumed")],
    "prospective_start": "2026-12-31",
    "rule": ("Models, weights and the accruals indicator definition are frozen at 2026-12-08 (stock-v2 3.x, valuation-6b 0.1.0). "
             "Signals are written to the existing append-only prospective signal record (no orders, no broker) each month from 2026-12-31; evaluation happens only after at least "
             "24 monthly observations (first look 2028-12) and any change to a frozen model starts a new prospective clock."),
}


# ------------------------------------------------------------------ country / industry ETF backtest audit
def audit_ci(bt: dict, run: str, start: str, end: str, cost_bps: float | None = None) -> dict:
    """Audit one run of docs/backtest.json over [start, end]. Rebalances = signals whose trade date falls in the window
    after the initial purchase."""
    R = bt["runs"][run]
    d = bt["dates"]
    cost_bps = cost_bps if cost_bps is not None else bt["meta"]["assumptions"]["cost_bps_one_way"]
    i0 = next(k for k, x in enumerate(d) if x >= start)
    i1 = max(k for k, x in enumerate(d) if x <= end)
    nav = pd.Series(R["nav"], index=pd.to_datetime(d))
    navw = nav.iloc[i0:i1 + 1]
    daily = navw.pct_change().dropna()
    P = [p for p in R["periods"] if p["end"] > d[i0] and p["start"] <= d[i1]]
    trades = [p for p in P if start <= p["start"] <= end]
    done = [p for p in trades if p["end"] <= d[i1] and not p.get("open")]          # the site's "completed rebalances"
    # costs: reported vs turnover x rate
    rep = sum(p["cost"] for p in trades)
    recon = sum(p["turnover"] * cost_bps / 1e4 for p in trades)
    drag = float(np.prod([1 - p["cost"] for p in trades]) - 1)
    # concentration and contributions
    W = pd.DataFrame([p["weights"] for p in P]).fillna(0.0)
    contrib = pd.DataFrame([p["contrib"] for p in P]).fillna(0.0).sum().sort_values(ascending=False)
    cash = [p["info"].get("cash", 0.0) for p in P]
    Wn = W.div(W.sum(axis=1).replace(0, np.nan), axis=0)       # invested weights (cash excluded)
    hhi = (Wn ** 2).sum(axis=1)
    ci = pd.Series(bt.get("cash_index") or [], index=pd.to_datetime(d[:len(bt.get("cash_index") or [])]))
    cash_ret = []
    for p in P:
        if len(ci) and p["start"] in ci.index.strftime("%Y-%m-%d") and p["end"] in ci.index.strftime("%Y-%m-%d"):
            cr = ci[p["end"]] / ci[p["start"]] - 1
            cash_ret.append(p["info"].get("cash", 0.0) * cr)
    bench = pd.Series(bt["benchmarks"]["SPY"], index=pd.to_datetime(d)).iloc[i0:i1 + 1]
    tot, btot = float(navw.iloc[-1] / navw.iloc[0] - 1), float(bench.iloc[-1] / bench.iloc[0] - 1)
    yrs = (navw.index[-1] - navw.index[0]).days / 365.25
    period_ret = pd.Series([p["ret"] for p in done], index=pd.to_datetime([p["end"] for p in done]))
    countries = [x for x in contrib.index]
    top5 = contrib.head(5)
    return {
        "run": run, "window": [d[i0], d[i1]], "years": round(yrs, 3),
        "total_return": tot, "cagr": (1 + tot) ** (1 / yrs) - 1, "spy_total": btot, "spy_cagr": (1 + btot) ** (1 / yrs) - 1,
        "periods_held": len(P), "trades_in_window": len(trades), "rebalances_after_initial": max(0, len(trades) - 1),
        "daily": risk_metrics(daily, 252), "completed_periods_metrics": risk_metrics(period_ret, 12),
        "completed_periods": len(done),
        "costs": {"assumed_bps_per_unit_turnover": cost_bps, "sum_reported": rep, "sum_turnover_x_rate": recon,
                  "completed_periods_cost": sum(p["cost"] for p in done), "completed_periods_turnover": sum(p["turnover"] for p in done),
                  "open_period_cost": sum(p["cost"] for p in trades if p not in done),
                  "reconciles": abs(rep - recon) < 1e-6, "compounded_drag": drag, "total_turnover": sum(p["turnover"] for p in trades),
                  "avg_turnover_per_trade": float(np.mean([p["turnover"] for p in trades])) if trades else None,
                  "explanation": ("Turnover is the sum of absolute weight changes (buys + sells as a share of NAV); each unit of turnover is charged "
                                  f"{cost_bps:g} bp, so total cost = total turnover x {cost_bps:g} bp. The initial purchase counts as turnover.")},
        "concentration": {"holdings_per_period": float((W > 0).sum(axis=1).mean()), "max_single_weight": float(W.max().max()),
                          "avg_max_weight": float(W.max(axis=1).mean()), "avg_hhi_invested": float(hhi.mean()), "effective_n_invested": float((1 / hhi).mean()),
                          "periods_held_by_ticker": (W > 0).sum().sort_values(ascending=False).head(10).to_dict()},
        "cash": {"avg_weight": float(np.mean(cash)), "max_weight": float(np.max(cash)), "contribution": float(np.sum(cash_ret)) if cash_ret else None},
        "contributions": {"by_ticker": contrib.round(5).to_dict(), "top5_sum": float(top5.sum()),
                          "sum_all": float(contrib.sum()), "top5_share_of_arithmetic_sum": float(top5.sum() / contrib.sum()) if contrib.sum() else None},
        "currency": ("All holdings are US-listed USD ETFs; returns embed each country's currency move against USD (no hedging). "
                     "A local-currency vs FX decomposition needs local index total returns, which are not in this dataset."),
        "tickers": countries,
        "label": "reconstructed research backtest (ETF prices, signals rebuilt from point-in-time CLI with a publication lag); not live performance",
    }


# ------------------------------------------------------------------ stock research: costs and episodes
EPISODES = [  # calendar stress/recovery windows (month-end labels), used for descriptive regime breakdowns only
    ("2011 euro-area crisis", "2011-05", "2011-09"), ("2015-16 growth scare", "2015-06", "2016-02"),
    ("2018 Q4 tightening sell-off", "2018-10", "2018-12"), ("2020 COVID crash", "2020-02", "2020-03"),
    ("2020-21 recovery", "2020-04", "2021-12"), ("2022 inflation bear market", "2022-01", "2022-09"),
    ("2023-26 holdout", "2023-01", "2026-11"),
]


def episode_stats(ret: pd.Series, bench: pd.Series | None = None) -> list[dict]:
    out = []
    for name, a, b in EPISODES:
        r = ret[(ret.index.strftime("%Y-%m") >= a) & (ret.index.strftime("%Y-%m") <= b)].dropna()
        if len(r) == 0:
            continue
        row = {"episode": name, "from": a, "to": b, "months": len(r), "return": float((1 + r).prod() - 1)}
        if bench is not None:
            br = bench.reindex(r.index).dropna()
            row["benchmark"] = float((1 + br).prod() - 1) if len(br) == len(r) else None
        out.append(row)
    return out


def stock_cost_report(sbt: dict, bps=(0.0, 10.0, 25.0, 50.0), holdout_from: str = "2023-01") -> dict:
    """Gross and net-of-cost statistics for every stock-research strategy (archived returns are gross)."""
    idx = pd.to_datetime(sbt["months"])
    gen = (sbt.get("meta") or {}).get("generated")
    keep = idx <= pd.Timestamp(gen[:10]) if gen else np.ones(len(idx), bool)   # drop a partial final month
    spy = pd.Series(sbt["benchmarks"]["SPY"]["ret"] if isinstance(sbt["benchmarks"]["SPY"], dict) else sbt["benchmarks"]["SPY"], index=idx, dtype=float)
    out = {"_excluded_incomplete_months": [str(d.date()) for d in idx[~keep]]}
    for k, s in sbt["strategies"].items():
        r = pd.Series(s["ret"], index=idx, dtype=float)
        to = pd.Series(s["turnover"], index=idx, dtype=float)
        r = r[keep].dropna()
        full = cost_runs(r, to, bps)
        ho = r[r.index.strftime("%Y-%m") >= holdout_from]
        out[k] = {"label": s["label"], "full": full, "holdout": cost_runs(ho, to, bps) if len(ho) > 2 else None,
                  "avg_monthly_turnover": float(to.reindex(r.index).mean()), "episodes": episode_stats(r, spy)}
    return out


# ------------------------------------------------------------------ report
FEASIBILITY = [  # component, earliest defensible start with free data, earliest with named licensed data, binding constraint
    ("US stock prices, current universe", "2000 (Yahoo)", "1925 (CRSP)", "Yahoo has no delisted tickers: survivorship-biased"),
    ("US stock prices incl. delisted", "not available free", "2000 (EODHD/FMP delisted lists; coverage to verify) / 1925 (CRSP DLRET)", "needs EODHD_API_KEY, FMP_API_KEY or WRDS"),
    ("US fundamentals, point in time", "2009-2011 (SEC XBRL company facts with filing dates)", "1960s (Compustat PIT via WRDS)", "XBRL mandatory for large filers from 2009, all filers 2011"),
    ("Non-US fundamentals", "not available free", "2000 (EODHD; restated, not point in time)", "restated snapshots risk look-ahead; needs a lag haircut and PIT checks"),
    ("Country ETFs (actual)", "1996 (EWJ, EWG, EWU... launched Mar 1996); EWY 2000, EWZ 2000, EWC 1996, INDA 2012, MCHI 2011, KSA 2015", "same", "inception dates; earlier = proxy"),
    ("Industry ETFs (actual)", "1998-2006 (SPDR sectors Dec 1998; most industry ETFs 2006)", "same", "inception dates; earlier = proxy"),
    ("US industry proxy returns", "1926 (Ken French 49 industries)", "same", "proxy, not investable; labelled"),
    ("Country index proxies", "1970 (MSCI via licence) / ~1990s (OECD share price indices, monthly, price only)", "1970 (MSCI licence)", "free proxies are price-only"),
    ("OECD CLI", "1960s for G7; most others 1970s-1990s (revised data)", "same", "first-release vintages only from the OECD revisions database / archive"),
    ("US macro vintages", "1960s (ALFRED)", "same", "FRED_API_KEY"),
    ("Non-US macro vintages", "first archive date (from this project's VintageStore)", "partial (OECD MEI revisions)", "revised data before archive start creates look-ahead"),
]


def selection_bias(bt: dict) -> dict:
    """Multiple-testing view of the 16 reconstructed country/industry variants: deflated Sharpe of the best variant
    (Bailey-Lopez de Prado, n_trials = number of variants) and the probability of backtest overfitting (CSCV) on
    common-period weekly returns. Exploratory: the variants were not pre-registered."""
    from . import stats
    d = pd.to_datetime(bt["dates"])
    navs = pd.DataFrame({k: pd.Series(r["nav"], index=d, dtype=float) for k, r in bt["runs"].items()}).dropna()
    if len(navs) < 60:
        return {"note": "too little common history"}
    wl = navs.resample("W-FRI").last()
    if len(wl) and wl.index[-1] > navs.index[-1]:
        wl = wl.iloc[:-1]                         # the current week is incomplete: not a weekly observation
    wk = wl.pct_change().dropna()
    srs = wk.mean() / wk.std(ddof=1)
    best = srs.idxmax()
    r = wk[best]
    sk = float(((r - r.mean()) ** 3).mean() / r.std(ddof=0) ** 3)
    ku = float(((r - r.mean()) ** 4).mean() / r.std(ddof=0) ** 4)
    dsr = stats.deflated_sharpe(float(srs[best]), len(r), len(srs), float(srs.var(ddof=1)), sk, ku)
    pbo = stats.pbo_cscv(wk.values, n_splits=8)
    return {"variants": len(srs), "weeks": len(wk), "from": str(wk.index[0].date()), "to": str(wk.index[-1].date()),
            "best": best, "best_sharpe_annual": float(srs[best] * math.sqrt(52)),
            "median_sharpe_annual": float(srs.median() * math.sqrt(52)), "deflated_sharpe": dsr, "pbo": pbo,
            "reading": ("DSR is the probability that the best variant's true Sharpe exceeds the maximum expected from "
                        f"{len(srs)} tries by luck; PBO is the share of half-sample splits where the in-sample winner lands in the bottom half "
                        "out of sample. Both treat the 16 variants as the whole search, which understates the true number of choices made.")}


def build_report(bt: dict, sbt: dict | None, window=("2024-12-09", "2026-12-07"), run="geo-5-conviction-monthly") -> dict:
    rep = {"audit_ci": audit_ci(bt, run, *window), "feasibility": [dict(zip(("component", "free", "licensed", "constraint"), r)) for r in FEASIBILITY],
           "prospective": PROSPECTIVE}
    rep["selection_bias"] = selection_bias(bt)
    rep["audit_ci_all_runs"] = {k: {x: audit_ci(bt, k, *window)[x] for x in ("total_return", "cagr", "rebalances_after_initial")} for k in bt["runs"]}
    if sbt:
        rep["stock_costs"] = stock_cost_report(sbt)
    return rep


def main(argv=None):
    import argparse
    import json
    from pathlib import Path
    ap = argparse.ArgumentParser(description="Phase 6B backtest audit (writes a new report; archives are read-only)")
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    ap.add_argument("--out", type=Path, default=Path("docs/research/phase6b_audit.json"))
    ap.add_argument("--start", default="2024-12-09")
    ap.add_argument("--end", default="2026-12-07")
    ap.add_argument("--run", default="geo-5-conviction-monthly")
    ap.add_argument("--long", action="store_true", help="also run the long free-data reconstruction (network; research stage)")
    a = ap.parse_args(argv)
    if a.long:
        print(long_reconstruction(a.out.parent))
    bt = json.loads((a.docs / "backtest.json").read_text())
    sp = a.docs / "research" / "stock_backtest.json"
    rep = build_report(bt, json.loads(sp.read_text()) if sp.exists() else None, (a.start, a.end), a.run)
    from datetime import datetime, timezone
    rep["generated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    a.out.write_text(json.dumps(rep, indent=1, default=str))
    print(f"wrote {a.out}")
    return 0



# ------------------------------------------------------------------ long reconstruction (research stage)
def long_reconstruction(out: Path, start_px: str = "1996-01-01", cli_start: str = "1990-01") -> dict:
    """The production reconstruction (`backtest.run_all`, unchanged rules and grid) run on the longest free history:
    Yahoo max price history for the current ETF list and the OECD CLI from 1990. Labelled reconstructed and
    survivorship-limited: ETFs enter only once they trade, the ETF list is today's, and CLI history is revised."""
    import json as _json
    from . import backtest, fetchers
    from . import config
    etfs = sorted({c[3] for c in config.COUNTRIES} | {x[2] for x in config.SECTORS} | {i[1] for i in config.INDUSTRIES}
                  | set(config.EXTRA_PRICE_TICKERS))
    px = fetchers.fetch_prices(etfs, period="max")
    px = px.loc[start_px:].sort_index()
    cli = fetchers.fetch_oecd_cli(start=cli_start)
    fred = fetchers.fetch_fred(start=start_px)
    sw = fetchers.fetch_sector_weights([c[3] for c in config.COUNTRIES])
    bt = backtest.run_all(px, cli, fred, sw, None)
    sh = bt.pop("score_history", None)
    first = {c: str(px[c].first_valid_index().date()) for c in px.columns if px[c].first_valid_index() is not None}
    bt["meta"].update({"mode": "long reconstruction (research)", "label": "reconstructed · survivorship-limited",
                       "instrument_first_price": first,
                       "limitations": bt["meta"]["limitations"] + [
                           "Long history: an ETF is eligible only from its first price; early years have fewer instruments (see instrument_first_price).",
                           "Opportunity (country x industry) eligibility uses today's ETF sector weights throughout.",
                           "Not investable before each ETF existed; no proxy returns are spliced in."]})
    out.mkdir(parents=True, exist_ok=True)
    (out / "backtest_long.json").write_text(_json.dumps(bt, default=str, separators=(",", ":")))
    if sh:
        (out / "score_history_long.json").write_text(_json.dumps(sh, default=str, separators=(",", ":")))
    return {"first_trade": bt["meta"]["first_trade"], "signals": bt["meta"]["signals"]}


if __name__ == "__main__":
    raise SystemExit(main())

