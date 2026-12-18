"""RESEARCH LAYER - unified security forecast contract (shadow mode): ONE record per security, horizon and benchmark.

ISOLATION: shadow only. Nothing here is read by the desk, the rules engine, the broker or compass/selection.py; no
record can authorise a trade or change a production proposal. The signal is the RESEARCH ranking
(docs/research/research_ranking.json), not the production score.
PROMOTION GATE (added when the research ranking was restored): the IC_PRIOR alpha is applied only while the research
ranking's point-in-time validation (docs/research/research_ranking_validation.json) shows a positive 6-month mean rank IC
with two-sided p < 0.05. Otherwise every expected excess return is 0 and the contract is a risk forecast only; the
gate's evidence is recorded in every build. The gate never raises IC_PRIOR and no value is fitted to the validation.

Consumers (one source of truth): Decision Centre proposals (shown with each proposal), security pages, and forecast
learning (the append-only ledger below). The production ranking is NOT changed by this module: switching ranking and
sizing to the contract is a separate, authorised step after calibration.

MODEL forecast-contract-1.0.0, structural and deliberately conservative (Grinold: alpha = IC x residual vol x score):
  coverage       ranked equities plus the security master's ETFs (risk-only: no ETF return signal exists, alpha = 0)
  signal z       the selection composite score (valuation, downside, quality, strength, confidence, risk), ranked across
                 securities that pass every gate (ladder level 7) and mapped to a standard normal score; others z = 0
  alpha (excess) IC_PRIOR x residual vol over the horizon x z, only at horizons the valuation signal is meant for
                 (6 and 12 months). 1 and 3 months: alpha = 0 (no validated short-horizon signal: a risk forecast only).
                 IC_PRIOR = 0.02 is an ASSUMPTION (the platform's own tests found no significant stock-level IC); it is
                 replaced only by a calibrated value that passes the promotion gate.
  expected       rf x h + beta x ERP x h + alpha (beta = the row's market-factor beta, shrunk 1/3 toward 1)
  uncertainty    residual vol sigma_e = sqrt(vol^2 - beta^2 sigma_m^2), sigma_m = benchmark realised vol (1 year);
                 excess-return 90% interval alpha +/- 1.645 sigma_e sqrt(h); P(outperform) = Phi(alpha / sigma_e sqrt(h))
  downside       5th percentile and normal expected shortfall (95%) of the absolute return; worst macro stress from the
                 ranking's scenario losses (a hypothetical, reported separately)
  conviction     alpha / (sigma_e sqrt(h)) (information ratio); sizing hint = conviction x min(1, 20% / sigma_e) x 0.5
                 while uncalibrated: at equal conviction, more uncertainty means a smaller position
Normal approximation (fat tails understate the tail; stated). Benchmark: SPY for every security in v1 (recorded per
record so later versions can vary it). Data vintage: ranking build, price and valuation dates, thesis date.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

VERSION = "forecast-contract-1.0.0"
HORIZONS = (1, 3, 6, 12)                 # months
ALPHA_HORIZONS = (6, 12)                 # horizons the valuation signal targets
IC_PRIOR, RF, ERP = 0.02, 0.04, 0.05     # assumptions (stated in every record)
BENCH = "SPY"


def _ncdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _probit(p: float) -> float:          # inverse normal CDF (Acklam), p in (0,1)
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02, 1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02, 6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00, -2.549671010322346e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
    q = min(max(p, 1e-9), 1 - 1e-9)
    if q < 0.02425:
        u = math.sqrt(-2 * math.log(q))
        return (((((c[0] * u + c[1]) * u + c[2]) * u + c[3]) * u + c[4]) * u + c[5]) / ((((d[0] * u + d[1]) * u + d[2]) * u + d[3]) * u + 1)
    if q > 1 - 0.02425:
        return -_probit(1 - q)
    u = q - 0.5
    r = u * u
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * u / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


UNCALIBRATED_SHRINK, TARGET_RESID_VOL = 0.5, 0.20


def _size(ir: float, se: float) -> float:
    """sizing hint in [0, 1]: conviction (IR) scaled down by residual uncertainty (weight ~ alpha / sigma^2, so a
    noisier security gets less at equal conviction) and halved while the model is uncalibrated"""
    return max(0.0, min(1.0, ir / 0.5 * min(1.0, TARGET_RESID_VOL / se) * UNCALIBRATED_SHRINK)) if se > 0 else 0.0


def _vol(docs: Path, sym: str) -> float | None:
    """realised 1-year volatility from the price store (adjusted closes); the same store the ranking reads"""
    from .market import safe
    p = Path(docs) / "market/prices" / f"{safe(sym)}.json"
    if not p.exists():
        return None
    c = [b[5] or b[4] for b in json.loads(p.read_text())["bars"][-253:] if (b[5] or b[4])]
    r = [c[i] / c[i - 1] - 1 for i in range(1, len(c))]
    if len(r) < 120:
        return None
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1) * 252)


def _rets(docs: Path, sym: str) -> dict:
    from .market import safe
    p = Path(docs) / "market/prices" / f"{safe(sym)}.json"
    if not p.exists():
        return {}
    b = [(x[0], x[5] or x[4]) for x in json.loads(p.read_text())["bars"][-253:] if (x[5] or x[4])]
    return {b[i][0]: b[i][1] / b[i - 1][1] - 1 for i in range(1, len(b))}


def _beta(docs: Path, sym: str, bench: dict) -> float | None:
    """1-year OLS beta of daily returns on the benchmark (common dates); None below 120 common days"""
    r = _rets(docs, sym)
    d = [k for k in r if k in bench]
    if len(d) < 120:
        return None
    x, y = [bench[k] for k in d], [r[k] for k in d]
    mx, my = sum(x) / len(x), sum(y) / len(y)
    v = sum((a - mx) ** 2 for a in x)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / v if v else None


def _invalidation(docs: Path) -> dict:
    p = Path(docs) / "history/research_memory.json"
    if not p.exists():
        return {}
    out = {}
    for t, snaps in (json.loads(p.read_text()).get("companies") or {}).items():
        if snaps:
            s = snaps[-1]
            out[t] = {"date": s.get("date"), "conditions": [{k: c.get(k) for k in ("metric", "op", "threshold", "current", "text")} for c in (s.get("thesis") or {}).get("invalidation", [])],
                      "met": [c.get("text") for c in ((s.get("review") or {}).get("met") or [])] if isinstance((s.get("review") or {}).get("met"), list) else None}
    return out


GATE_P = 0.05


def signal_gate(docs: Path) -> dict:
    """whether the research signal may carry alpha: positive 6-month IC with p < GATE_P in the point-in-time validation"""
    p = Path(docs) / "research/research_ranking_validation.json"
    if not p.exists():
        return {"passed": False, "reason": "no point-in-time validation of the research ranking"}
    v = json.loads(p.read_text())
    s = ((v.get("ic") or {}).get("research") or {}).get("6m") or {}
    ic, pv = s.get("mean_ic"), s.get("p_two_sided")
    ok = ic is not None and pv is not None and ic > 0 and pv < GATE_P
    return {"passed": ok, "mean_ic_6m": ic, "p_two_sided": pv, "months": s.get("n"), "window": v.get("window"),
            "reason": "validated" if ok else f"research signal not validated (6-month mean IC {ic}, p {pv}): expected excess set to 0"}


def build(docs: Path, now: datetime | None = None) -> dict:
    docs = Path(docs)
    R = json.loads((docs / "research/research_ranking.json").read_text())
    gate = signal_gate(docs)
    ic_used = IC_PRIOR if gate["passed"] else 0.0
    sm = _vol(docs, BENCH)
    inv = _invalidation(docs)
    ts = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    elig = sorted((r for r in R["rows"] if r.get("level") == 7 and r.get("score") is not None), key=lambda r: r["score"])
    z = {r["ticker"]: _probit((i + 0.5) / len(elig)) for i, r in enumerate(elig)} if elig else {}
    wts = R.get("weights") or {}
    recs, skipped = [], []
    bench = _rets(docs, BENCH)
    ep = docs / "research/earnings_snapshot.json"
    earn = json.loads(ep.read_text()).get("securities", {}) if ep.exists() else {}
    smp = docs / "universe/security_master.json"
    etfs = [m for m in (json.loads(smp.read_text())["securities"] if smp.exists() else []) if m.get("instrument_kind") == "etf"]
    rows = R["rows"] + [{"ticker": m["yahoo"], "currency": m.get("trading_currency"), "kind": "etf", "level": None, "name": m.get("name")} for m in etfs]
    for r in rows:
        t, vol = r["ticker"], r.get("vol")
        vol_src = "ranking"
        if not vol:
            vol, vol_src = _vol(docs, t), "price store (1 year)"
        if not vol or sm is None:
            skipped.append({"ticker": t, "reason": "no volatility history" if not vol else f"no {BENCH} volatility"})
            continue
        b_raw = ((r.get("betas") or {}).get("market"))
        b_src = "ranking factor model (shrunk 1/3 to 1)"
        if not isinstance(b_raw, (int, float)):
            b_raw, b_src = _beta(docs, t, bench), "1-year regression on SPY (shrunk 1/3 to 1)"
        beta = 1 + (b_raw - 1) * (2 / 3) if isinstance(b_raw, (int, float)) else 1.0
        if not isinstance(b_raw, (int, float)):
            b_src = "none: beta = 1 assumed (under 120 common days)"
        se = math.sqrt(max(vol ** 2 - (beta * sm) ** 2, (0.25 * vol) ** 2))          # floor: at least a quarter of total vol is idiosyncratic
        zi = z.get(t, 0.0)
        drivers = sorted(({"signal": k, "percentile": v, "weight": wts.get(k)} for k, v in (r.get("components") or {}).items()), key=lambda d: -(d["weight"] or 0) * abs((d["percentile"] or 0.5) - 0.5))
        hz = {}
        for h in HORIZONS:
            y = h / 12
            alpha = ic_used * se * math.sqrt(y) * zi if h in ALPHA_HORIZONS else 0.0
            sd_e, sd_t = se * math.sqrt(y), vol * math.sqrt(y)
            exp_abs = RF * y + beta * ERP * y + alpha
            ir = alpha / sd_e if sd_e else 0.0
            hz[str(h)] = {"expected_return": exp_abs, "expected_excess": alpha, "p_outperform": _ncdf(ir),
                          "excess_interval_90": [alpha - 1.645 * sd_e, alpha + 1.645 * sd_e], "residual_vol_h": sd_e, "total_vol_h": sd_t,
                          "p05_return": exp_abs - 1.645 * sd_t, "es95_return": exp_abs - 2.0627 * sd_t, "conviction": ir,
                          "sizing_hint": _size(ir, se) if (h in ALPHA_HORIZONS and gate["passed"]) else 0.0, "alpha_applied": h in ALPHA_HORIZONS and gate["passed"]}
        recs.append({"ticker": t, "benchmark": BENCH, "currency": r.get("currency"), "beta": beta,
                     "beta_source": b_src, "vol_source": vol_src, "kind": r.get("kind", "equity"),
                     "signal": {"z": zi, "eligible": t in z, "drivers": drivers[:4]},
                     "earnings": ({k: earn[t].get(k) for k in ("revision_30d", "revision_90d", "last_surprise", "dispersion", "next_report", "flags")} | {"use": "context only: not in alpha (shadow, unvalidated)"}) if t in earn else None,
                     "worst_macro_stress": r.get("worst_stress"),
                     "invalidation": (inv.get(t) or {}).get("conditions") or [], "thesis_date": (inv.get(t) or {}).get("date"),
                     "vintage": {"price_date": r.get("price_date"), "valuation_date": r.get("valuation_date")}, "horizons": hz})
    return {"generated": ts, "version": VERSION, "status": "shadow", "layer": "research", "authorizes_trades": False, "signal_gate": gate,
            "benchmark": BENCH, "benchmark_vol": sm, "horizons": list(HORIZONS),
            "model": {"version": VERSION, "ic_prior": IC_PRIOR, "ic_applied": ic_used, "rf": RF, "erp": ERP, "alpha_horizons": list(ALPHA_HORIZONS), "calibrated": False,
                      "short_horizon_note": "1 and 3 months: no validated signal; risk forecast only (expected excess 0)",
                      "stress_note": "worst_macro_stress is a hypothetical scenario loss from the ranking's stress model"},
            "vintage": {"ranking": R.get("generated"), "ranking_version": R.get("version"), "ranking_layer": R.get("layer")}, "securities": recs, "skipped": skipped, "method": __doc__.strip(),
            "summary": {"securities": len(recs), "records": len(recs) * len(HORIZONS), "with_signal": len(z), "skipped": len(skipped)}}


def record(F: dict, ticker: str, horizon: int) -> dict | None:
    """the contract record for one security, horizon and benchmark (flattened view of the stored file)"""
    s = next((x for x in F["securities"] if x["ticker"] == ticker), None)
    if not s or str(horizon) not in s["horizons"]:
        return None
    return {**{k: v for k, v in s.items() if k != "horizons"}, "horizon_months": horizon, **s["horizons"][str(horizon)],
            "model": F["model"], "vintage": {**F["vintage"], **s["vintage"]}, "forecast_at": F["generated"], "status": F["status"]}


def _context(docs: Path) -> dict:
    """sector, listing country and market-cap bucket per symbol, and the regime label, recorded WITH each forecast so
    evaluation never re-labels history with today's classification"""
    docs = Path(docs)
    out = {"_regime": None}
    try:
        out["_regime"] = (json.loads((docs / "data.json").read_text()).get("regime") or {}).get("us_phase")
    except Exception:  # noqa: BLE001
        pass
    p = docs / "universe/screener.json"
    for r in (json.loads(p.read_text())["rows"] if p.exists() else []):
        mc = r.get("mcap")
        out[r.get("y") or r["t"]] = {"s": r.get("s"), "c": r.get("c"), "mc": None if not mc else "large" if mc >= 1e10 else "mid" if mc >= 2e9 else "small"}
    return out


def append_ledger(path: Path, F: dict, ctx: dict | None = None) -> int:
    """append-only learning record: the first build of each month (12m and 3m horizons), never rewritten"""
    path = Path(path)
    month = F["generated"][:7]
    if path.exists() and any(json.loads(x).get("month") == month for x in path.read_text().splitlines()[-1:] if x.strip()):
        return 0
    ctx = ctx or {}
    rows = [{"month": month, "at": F["generated"], "t": x["ticker"], "h": x["horizon_months"], "b": x["benchmark"], "er": round(x["expected_return"], 5),
             "ex": round(x["expected_excess"], 5), "sd": round(x["residual_vol_h"], 5), "v": x["model"]["version"], "rg": ctx.get("_regime"),
             **{k: (ctx.get(x["ticker"]) or {}).get(k) for k in ("s", "c", "mc")}}
            for x in (record(F, s["ticker"], h) for s in F["securities"] for h in (3, 12)) if x]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
    return len(rows)


def evaluate(docs: Path, ledger: Path, today: str | None = None) -> dict:
    """walk-forward scoring of every MATURED ledger forecast (forecast month + horizon has passed and prices exist):
    realised return and excess vs the benchmark from the first close on/after the forecast date; error, 90%-interval
    coverage (should be about 90%), Brier score of P(outperform), hit rate, by sector / country / size / regime / model
    version, drift (mean error by forecast month) and the largest misses. Failures are kept, never filtered out."""
    from datetime import date
    docs, today = Path(docs), today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows = [json.loads(x) for x in Path(ledger).read_text().splitlines() if x.strip()] if Path(ledger).exists() else []
    px = {}

    def close_on(sym, d):
        if sym not in px:
            from .market import safe
            p = docs / "market/prices" / f"{safe(sym)}.json"
            px[sym] = [(b[0], b[5] or b[4]) for b in json.loads(p.read_text())["bars"] if (b[5] or b[4])] if p.exists() else []
        return next(((dd, v) for dd, v in px[sym] if dd >= d), None)

    def add_months(d, m):
        y, mo = int(d[:4]), int(d[5:7]) + m
        y, mo = y + (mo - 1) // 12, (mo - 1) % 12 + 1
        return date(y, mo, min(int(d[8:10]), 28)).isoformat()
    scored, pending, nodata = [], 0, 0
    for r in rows:
        d0 = r["at"][:10]
        d1 = add_months(d0, r["h"])
        if d1 > today:
            pending += 1
            continue
        a0, a1, b0, b1 = close_on(r["t"], d0), close_on(r["t"], d1), close_on(r["b"], d0), close_on(r["b"], d1)
        if not (a0 and a1 and b0 and b1) or a1[0] > add_months(d1, 1):
            nodata += 1
            continue
        ra, rb = a1[1] / a0[1] - 1, b1[1] / b0[1] - 1
        xs = ra - rb
        p_out = _ncdf(r["ex"] / r["sd"]) if r["sd"] else 0.5
        scored.append({**r, "realised": ra, "realised_excess": xs, "error": xs - r["ex"], "inside_90": abs(xs - r["ex"]) <= 1.645 * r["sd"],
                       "brier": (p_out - (1.0 if xs > 0 else 0.0)) ** 2, "hit": (xs > 0) == (r["ex"] > 0) if r["ex"] else None})

    def summ(g):
        if not g:
            return None
        n = len(g)
        hits = [x["hit"] for x in g if x["hit"] is not None]
        return {"n": n, "mean_error": sum(x["error"] for x in g) / n, "mae": sum(abs(x["error"]) for x in g) / n,
                "coverage_90": sum(x["inside_90"] for x in g) / n, "brier": sum(x["brier"] for x in g) / n,
                "hit_rate": sum(hits) / len(hits) if hits else None, "mean_realised_excess": sum(x["realised_excess"] for x in g) / n,
                "status": "insufficient (under 30 matured forecasts)" if n < 30 else "evaluated"}

    def by(key):
        groups = {}
        for x in scored:
            groups.setdefault(f"{x['h']}m|{x.get(key) or 'unknown'}", []).append(x)
        return {k: summ(v) for k, v in sorted(groups.items())}
    return {"generated": today, "ledger_rows": len(rows), "matured": len(scored), "pending": pending, "no_price_data": nodata,
            "overall": {f"{h}m": summ([x for x in scored if x["h"] == h]) for h in sorted({x["h"] for x in rows})},
            "by_sector": by("s"), "by_country": by("c"), "by_size": by("mc"), "by_regime": by("rg"), "by_model": by("v"), "drift_by_month": by("month"),
            "largest_misses": sorted(({k: x[k] for k in ("t", "h", "month", "ex", "realised_excess", "error")} for x in scored), key=lambda x: -abs(x["error"]))[:20],
            "layer": "research", "note": "walk-forward: each forecast is scored only against prices after it was recorded; nothing is re-estimated. "
                    "No result changes the production ranking, weights or sizing."}


def _round(o, d: int = 5):
    if isinstance(o, float):
        return round(o, d)
    if isinstance(o, dict):
        return {k: _round(v, d) for k, v in o.items()}
    if isinstance(o, list):
        return [_round(v, d) for v in o]
    return o


def main(argv=None) -> int:
    from .history import clean, write_json_atomic
    F = build(Path("docs"))
    write_json_atomic(Path("docs/research/security_forecasts.json"), clean(_round(F)))
    led = Path("docs/history/security_forecast_ledger.jsonl")
    n = append_ledger(led, F, _context(Path("docs")))
    E = evaluate(Path("docs"), led)
    write_json_atomic(Path("docs/research/forecast_evaluation.json"), clean(_round(E)))
    print(F["summary"], "ledger rows", n, "matured", E["matured"], "pending", E["pending"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
