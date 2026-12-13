"""Performance, attribution and accountability for the autopilot (docs/autopilot/performance.json).

RETURNS   daily NAV (cash, dividends, fees and costs included) = a total return. Benchmarks: ACWI (primary) and SPY as
          total-return indices from closes plus dividends on the ex-date; the passive policy portfolio and 60/40 are
          rebalanced monthly from the same total-return indices with no costs (stated). Alternatives recorded by the
          engine are tracked as shadow portfolios with 10 bp per unit of turnover.
RATIOS    annualised with 252 days; Sharpe and Sortino over the 3-month T-bill (DGS3MO, point-in-time; 0% if
          unavailable, stated); beta, Jensen's alpha, tracking error and information ratio vs ACWI and vs policy; each
          ratio is reported only with >= 63 daily observations, with its sample size and a t-statistic.
ATTRIBUTION  position contributions w[t-1] x r[t]; by class, region, sector and currency exposure; active return vs the
          policy split into validated tilts, research sleeve, risk scaling and implementation (residual: drift,
          execution timing and costs); Brinson-Fachler allocation / selection / interaction by asset class vs the
          policy (arithmetic daily sums, not compounded); beta-explained vs residual return vs ACWI.
FORECASTS conviction records are scored only after their 21-trading-day horizon: hit rate, Brier score and reliability
          of P(outperform), rank IC of expected returns, and outcome by conviction bucket, class and regime.
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np

from ..history import clean, read_json, write_json_atomic
from ..model_governance import calibration
from ..trading.evaluate import round_trips
from . import config as C

MIN_OBS = 63


def _tr_series(pb, sym, dates):
    tri = dict(pb.total_return_index(sym))
    return [tri.get(d) for d in dates]


def _mix(pb, weights: dict, dates: list[str], rebalance: str = "M") -> list[float]:
    idx = {s: dict(pb.total_return_index(s)) for s in weights if pb.has(s)}
    w = {s: v for s, v in weights.items() if s in idx}
    cash = 1 - sum(w.values())
    out, v, hold = [1.0], 1.0, None
    for d0, d1 in zip(dates, dates[1:]):
        if hold is None or (rebalance == "M" and d1[:7] != d0[:7]):
            hold = dict(w)
        r = sum(hold[s] * (idx[s].get(d1, idx[s].get(d0, 1)) / idx[s].get(d0, 1) - 1) for s in hold if idx[s].get(d0))
        v *= 1 + r
        tot = sum(hold[s] * idx[s].get(d1, 1) / idx[s].get(d0, 1) for s in hold if idx[s].get(d0)) + cash
        hold = {s: hold[s] * idx[s].get(d1, 1) / idx[s].get(d0, 1) / tot for s in hold if idx[s].get(d0)}
        out.append(v)
    return out


def stats(r: np.ndarray, rf_d: float = 0.0, b: np.ndarray | None = None) -> dict:
    n = len(r)
    out = {"observations": n}
    if n < 2:
        return out | {"insufficient": "fewer than 2 daily returns"}
    g = np.cumprod(1 + r)
    peak = np.maximum.accumulate(np.r_[1.0, g])[1:]
    ddser = g / peak - 1
    trough = int(ddser.argmin())
    rec = next((i - trough for i in range(trough, n) if g[i] >= peak[trough]), None) if ddser[trough] < 0 else 0
    ann = g[-1] ** (252 / n) - 1
    sd = r.std(ddof=1)
    dn = math.sqrt(np.mean(np.minimum(r - rf_d, 0) ** 2))
    k = max(1, int(0.025 * n))
    out |= {"total_return": float(g[-1] - 1), "annualised_return": float(ann), "volatility": float(sd * math.sqrt(252)), "downside_deviation": float(dn * math.sqrt(252)),
            "max_drawdown": float(ddser.min()), "recovery_days": rec, "current_drawdown": float(ddser[-1]),
            "expected_shortfall_97_5": float(-np.sort(r)[:k].mean()), "best_day": float(r.max()), "worst_day": float(r.min())}
    ok = n >= MIN_OBS
    out["reliable"] = ok
    if not ok:
        out["note"] = f"{n} daily observations: ratios need at least {MIN_OBS} and are not shown"
        return out
    ex = r - rf_d
    out |= {"sharpe": float(ex.mean() / sd * math.sqrt(252)) if sd else None, "sortino": float(ex.mean() / dn * math.sqrt(252)) if dn else None,
            "calmar": float(ann / -ddser.min()) if ddser.min() < 0 else None, "sharpe_t": float(ex.mean() / sd * math.sqrt(n)) if sd else None}
    if b is not None and len(b) == n:
        bx = b - rf_d
        beta = float(np.cov(ex, bx)[0, 1] / bx.var(ddof=1)) if bx.var() > 0 else None
        a = r - b
        te = a.std(ddof=1)
        out |= {"beta": beta, "jensen_alpha": float((ex.mean() - (beta or 0) * bx.mean()) * 252) if beta is not None else None,
                "tracking_error": float(te * math.sqrt(252)), "information_ratio": float(a.mean() / te * math.sqrt(252)) if te else None,
                "active_return_annual": float(a.mean() * 252), "active_t": float(a.mean() / te * math.sqrt(n)) if te else None,
                "beta_explained_return": float((beta or 0) * bx.mean() * 252), "hit_rate_vs_benchmark": float(np.mean(a > 0)),
                "correlation": float(np.corrcoef(r, b)[0, 1])}
    return out


def build(docs: Path, out_dir: Path, pb, cfg: dict, now: datetime) -> dict:
    hist = read_json(out_dir / "history.json", None) or {}
    nav = hist.get("nav") or []
    res = {"generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "method": __doc__.strip(), "capital": cfg["starting_capital"]}
    if len(nav) < 2:
        res["status"] = f"{len(nav)} valuation(s) so far: performance starts after the second market day"
        write_json_atomic(out_dir / "performance.json", clean(res))
        return res
    dates, v = [x[0] for x in nav], np.array([x[1] for x in nav], float)
    r = v[1:] / v[:-1] - 1
    rf_d = 0.0
    try:
        from ..pit import PIT
        p = read_json(Path(docs) / "research/pit/macro.json", None)
        x = PIT(p).last("DGS3MO", dates[-1]) if p else None
        rf_d = (1 + x[1] / 100) ** (1 / 252) - 1 if x else 0.0
    except Exception:  # noqa: BLE001
        pass
    bench = cfg["benchmarks"]["primary"]
    curves = {"portfolio": list(v / v[0])}
    b = _tr_series(pb, bench, dates)
    if all(x is not None for x in b):
        curves[f"{bench} (primary, total return)"] = [x / b[0] for x in b]
    if pb.has("SPY"):
        s = _tr_series(pb, "SPY", dates)
        if all(x is not None for x in s):
            curves["SPY (total return)"] = [x / s[0] for x in s]
    pol = {s: w for s, w in cfg["policy"].items() if pb.has(s)}
    curves["policy (passive)"] = _mix(pb, pol, dates)
    sixty = cfg["benchmarks"]["others"].get("60/40")
    if isinstance(sixty, dict) and all(pb.has(s) for s in sixty):
        curves["60/40 ACWI/AGG"] = _mix(pb, sixty, dates)
    # shadow alternatives recorded by the engine
    tg = hist.get("targets") or {}
    for alt in ("min_variance", "inverse_vol"):
        vv, w, prev = [1.0], None, None
        for d0, d1 in zip(dates, dates[1:]):
            if d0 in tg and alt in tg[d0]["alternatives"]:
                nw = tg[d0]["alternatives"][alt]
                cost = 0.001 * sum(abs(nw.get(k, 0) - (w or {}).get(k, 0)) for k in set(nw) | set(w or {})) if w is not None else 0.001
                w = nw
            else:
                cost = 0.0
            rr = sum(x * ((pb.close(s, d1) or 0) / (pb.close(s, d0) or 1) - 1) for s, x in (w or {}).items() if pb.close(s, d0)) if w else 0.0
            vv.append(vv[-1] * (1 + rr - cost))
        curves[f"shadow: {alt.replace('_', ' ')}"] = vv
    bret = {k: np.diff(np.array(c)) / np.array(c[:-1]) for k, c in curves.items() if k != "portfolio"}
    bkey = next((k for k in curves if k.startswith(bench)), None)
    res["vs_primary"] = stats(r, rf_d, bret.get(bkey)) if bkey else stats(r, rf_d)
    res["vs_policy"] = stats(r, rf_d, bret["policy (passive)"])
    res["benchmarks"] = {k: stats(x, rf_d) for k, x in bret.items()}
    res["curves"] = {"dates": dates, **{k: [round(x, 6) for x in c] for k, c in curves.items()}}
    res["risk_free"] = {"daily": rf_d, "source": "DGS3MO (FRED, point-in-time store)" if rf_d else "unavailable: 0% used"}
    # rolling windows
    roll = {}
    for w, lab in ((63, "3m"), (126, "6m"), (252, "12m")):
        if len(r) >= w:
            pr = float(np.prod(1 + r[-w:]) - 1)
            roll[lab] = {"portfolio": pr, **{k: float(np.prod(1 + x[-w:]) - 1) for k, x in bret.items()}}
        else:
            roll[lab] = {"insufficient": f"needs {w} days (has {len(r)})"}
    res["rolling"] = roll
    # calendar returns
    by_m, by_y = {}, {}
    for d, x in zip(dates[1:], r):
        by_m[d[:7]] = (1 + by_m.get(d[:7], 0)) * (1 + x) - 1
        by_y[d[:4]] = (1 + by_y.get(d[:4], 0)) * (1 + x) - 1
    res["monthly"], res["yearly"] = by_m, by_y
    # trades
    from ..trading.journal import Journal
    J = Journal(out_dir / "ledger.jsonl")
    fills = [r_["data"] for r_ in J.records("fill")]
    trips = round_trips(fills)
    wins, losses = [t["pnl"] for t in trips if t["pnl"] > 0], [t["pnl"] for t in trips if t["pnl"] <= 0]
    first = min((f["decision_date"] for f in fills), default=None)
    traded = sum(f["quantity"] * f["price"] for f in fills if f["decision_date"] != first)   # initial funding excluded
    res["trading"] = {"fills": len(fills), "round_trips": len(trips), "win_rate": len(wins) / len(trips) if trips else None,
                      "avg_win": float(np.mean(wins)) if wins else None, "avg_loss": float(np.mean(losses)) if losses else None,
                      "profit_factor": sum(wins) / -sum(losses) if losses and sum(losses) < 0 else None,
                      "turnover_annual": traded / float(v.mean()) * 252 / max(1, len(r)), "transaction_costs": sum(f["cost"] for f in fills),
                      "cost_drag_annual": sum(f["cost"] for f in fills) / float(v.mean()) * 252 / max(1, len(r)),
                      "dividends": sum(x["data"]["amount"] for x in J.records("dividend")),
                      "initial_funding_date": first,
                      "note": "turnover excludes the initial funding; win rate and profit factor use closed round trips on average cost (rebalancing trims count)"}
    # attribution
    W = hist.get("weights") or {}
    contrib, groups = {}, {"class": {}, "region": {}, "sector": {}, "currency": {}}
    comp = {"validated tilts": 0.0, "research sleeve": 0.0, "risk scaling": 0.0}
    brinson = {}
    rb_sum = 0.0
    TRI = {s: dict(pb.total_return_index(s)) for s in set(cfg["policy"]) | {k for w in W.values() for k in w} if pb.has(s)}
    for d0, d1 in zip(dates, dates[1:]):
        w0 = W.get(d0) or {}
        rets = {s: TRI[s][d1] / TRI[s][d0] - 1 for s in set(w0) | set(cfg["policy"]) if s in TRI and d0 in TRI[s] and d1 in TRI[s]}    # total returns
        for s, w in w0.items():
            c = w * rets.get(s, 0.0)
            contrib[s] = contrib.get(s, 0.0) + c
            u = C.UNIVERSE.get(s, ("other", "other", "other", None))
            for gname, val in (("class", u[0]), ("region", u[1]), ("sector", u[3] or "broad / not a sector fund"), ("currency", u[2])):
                groups[gname][val] = groups[gname].get(val, 0.0) + c
        polw = {s: w for s, w in cfg["policy"].items() if s in rets}
        rb = sum(w * rets[s] for s, w in polw.items())
        rb_sum += rb
        t = tg.get(d0)
        if t:
            cp = t["components"]
            comp["validated tilts"] += sum(x * rets.get(s, 0.0) for s, x in cp["validated"].items())
            comp["research sleeve"] += sum(x * rets.get(s, 0.0) for s, x in cp["research"].items())
            comp["risk scaling"] += (cp["risk_scale"] - 1) * sum(w * rets.get(s, 0.0) for s, w in cp["policy"].items())
        for cls in {C.UNIVERSE[s][0] for s in set(w0) | set(polw) if s in C.UNIVERSE}:
            wp = sum(w for s, w in w0.items() if C.UNIVERSE.get(s, ("",))[0] == cls)
            wb = sum(w for s, w in polw.items() if C.UNIVERSE[s][0] == cls)
            rpc = sum(w * rets.get(s, 0.0) for s, w in w0.items() if C.UNIVERSE.get(s, ("",))[0] == cls) / wp if wp else 0.0
            rbc = sum(w * rets[s] for s, w in polw.items() if C.UNIVERSE[s][0] == cls) / wb if wb else 0.0
            e = brinson.setdefault(cls, {"allocation": 0.0, "selection": 0.0, "interaction": 0.0})
            e["allocation"] += (wp - wb) * (rbc - rb)
            e["selection"] += wb * (rpc - rbc)
            e["interaction"] += (wp - wb) * (rpc - rbc)
    act_total = float(r.sum()) - rb_sum                     # NAV-based: includes costs, dividends and execution
    comp["implementation, drift and costs (residual)"] = act_total - sum(comp.values())
    res["attribution"] = {"positions": dict(sorted(contrib.items(), key=lambda kv: -kv[1])), **{f"by_{k}": v_ for k, v_ in groups.items()},
                          "active_vs_policy": {"total": act_total, **comp}, "brinson_vs_policy": brinson,
                          "note": "arithmetic sums of daily contributions (not compounded); currency is exposure-based (FX returns are not separated from local returns)"}
    if res["vs_primary"].get("beta") is not None:
        res["attribution"]["beta_vs_alpha"] = {"beta_explained_annual": res["vs_primary"]["beta_explained_return"], "jensen_alpha_annual": res["vs_primary"]["jensen_alpha"]}
    res["forecasts"] = score_forecasts(out_dir, pb)
    res["accountability"] = accountability(res)
    write_json_atomic(out_dir / "performance.json", clean(res))
    return res


def score_forecasts(out_dir: Path, pb) -> dict:
    p = out_dir / "convictions.jsonl"
    if not p.exists():
        return {"status": "no forecasts recorded"}
    recs = [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
    by_date = {}
    for r in recs:
        by_date.setdefault(r["date"], []).append(r)
    scored = []
    for d, rs in by_date.items():
        rel = {}
        for r in rs:
            rows = pb.closes(r["asset"])
            ds = [x for x, _ in rows]
            if d not in ds:
                continue
            i = ds.index(d)
            if i + r["horizon_days"] >= len(rows):
                continue                                         # outcome not yet known: never scored early
            rel[r["asset"]] = rows[i + r["horizon_days"]][1] / rows[i][1] - 1
        by_cls = {}
        for r in rs:
            if r["asset"] in rel:
                by_cls.setdefault(r["class"], []).append(rel[r["asset"]])
        for r in rs:
            if r["asset"] in rel and len(by_cls[r["class"]]) >= 2:
                out = rel[r["asset"]] - float(np.mean(by_cls[r["class"]]))
                scored.append({**r, "realised_21d": rel[r["asset"]], "realised_vs_class": out, "hit": int(out > 0)})
    if not scored:
        return {"recorded": len(recs), "scored": 0, "status": "no forecast has reached its 21-day horizon yet"}
    # non-overlapping sample: one forecast date every 21 market days
    ds = sorted({s["date"] for s in scored})
    keep = set(ds[::21])
    ind = [s for s in scored if s["date"] in keep]
    cal = calibration([s["p_outperform_21d"] for s in ind], [s["hit"] for s in ind]) if len(ind) >= 20 else None
    buckets = {}
    for s in ind:
        b = "0-10" if s["directional_conviction"] < 10 else "10-30" if s["directional_conviction"] < 30 else "30+"
        buckets.setdefault(b, []).append(s)
    def summ(xs):
        return {"n": len(xs), "hit_rate": float(np.mean([x["hit"] for x in xs])), "mean_realised_vs_class": float(np.mean([x["realised_vs_class"] for x in xs]))}
    rk = lambda a: np.argsort(np.argsort(a))
    ics = []
    for d in keep:
        xs = [s for s in ind if s["date"] == d]
        if len(xs) >= 5 and np.std([x["research_score"] for x in xs]) > 0:
            ics.append(float(np.corrcoef(rk([x["research_score"] for x in xs]), rk([x["realised_vs_class"] for x in xs]))[0, 1]))
    return {"recorded": len(recs), "scored": len(scored), "independent_sample": len(ind), "calibration": cal,
            "by_conviction": {k: summ(v) for k, v in sorted(buckets.items())},
            "by_class": {k: summ([s for s in ind if s["class"] == k]) for k in sorted({s["class"] for s in ind})},
            "by_regime": {str(k): summ([s for s in ind if str((s.get("regime") or {}).get("growth_phase")) == k]) for k in sorted({str((s.get("regime") or {}).get("growth_phase")) for s in ind})},
            "research_score_rank_ic": {"mean": float(np.mean(ics)) if ics else None, "dates": len(ics), "t": float(np.mean(ics) / np.std(ics, ddof=1) * math.sqrt(len(ics))) if len(ics) > 2 and np.std(ics) > 0 else None},
            "note": "scored only after the 21-day horizon; one forecast date per 21 market days to avoid overlap; calibration needs at least 20 independent forecasts"}


def accountability(res: dict) -> dict:
    p, q = res.get("vs_primary", {}), res.get("vs_policy", {})
    if not p.get("reliable"):
        return {"verdict": f"too early to judge: {p.get('observations', 0)} daily observations (needs {MIN_OBS} for any ratio and far more for a conclusion)"}
    def judge(x, lab):
        if x.get("active_t") is None:
            return f"vs {lab}: undetermined"
        t = x["active_t"]
        return f"vs {lab}: active return {x['active_return_annual']:+.1%} a year, IR {x['information_ratio']:+.2f}, t {t:+.1f} — " + (
            "significant outperformance" if t >= 2 else "significant underperformance" if t <= -2 else "not distinguishable from zero")
    return {"outperforming_primary": judge(p, "ACWI"), "active_decisions_vs_policy": judge(q, "the passive policy portfolio"),
            "risk_vs_primary": f"volatility {p['volatility']:.1%}, beta {p.get('beta') or float('nan'):.2f}",
            "conviction_link": (res.get("forecasts") or {}).get("by_conviction")}
