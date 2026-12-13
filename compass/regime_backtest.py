"""Point-in-time regime history and macro-strategy backtests by economy (docs/research/regime_backtest/<version>/).

QUESTION  If Macro Compass had classified each economy's regime at each month-end using only what was public then,
          and allocated on that basis, would it have beaten a passive local benchmark?

RECONSTRUCTION (month-end t, every economy with an OECD CLI and a country equity series)
  growth    OECD CLI months m with m + 2 <= t (publication lag) -> forecast.growth_phase (the live classifier).
            The CLI history is TODAY'S REVISED vintage: a stated look-ahead risk (no free CLI vintages).
  policy    BIS policy rate, months m with m + 1 <= t -> forecast.liquidity (the live classifier); rarely revised.
  inflation IMF annual CPI for year y is used from April of y + 1 (WEO publication); revised history, stated.
  US        a second, genuinely point-in-time classification from ALFRED first releases (payroll growth vs its own
            10-year median and 3-month momentum; core CPI): comparing the two measures what revisions are worth.
  Each month stores its evidence (values, as-of months, source, quality), confidence, model version and parameters.
  Records are permanent: months already stored are never rewritten; if a re-run would classify a stored month
  differently (data revisions) the stored record is kept and the disagreement is counted as revision drift.

STRATEGIES (pre-registered; nothing is fitted to returns)
  phase         equity weight expansion 1.0, recovery 1.0, slowdown 0.6, contraction 0.3; the rest in US T-bills
  phase_policy  as phase, minus 0.2 when policy is tightening during a slowdown or contraction
  methodology   fixed weights, or vol_scaled (equity weight x min(1, 20-year-median vol / trailing 12-month vol))
  rebalance     monthly or quarterly; 10 bp per unit of turnover. Decided at the month-end close (inputs were
                published earlier in the month), applied to the next month's return.
  Instruments   the US-listed iShares country ETF (USD, dividends reinvested: Yahoo adjusted close) and 3-month
                T-bills (DGS3MO; 0 when unavailable, stated). Strategy and benchmark share the same currency (USD).
BENCHMARKS  local: the same country ETF bought and held (the economy's broad equity market, in USD);
            passive: a constant 75% equity / 25% T-bill mix (comparable average risk), rebalanced monthly.
STATISTICS  monthly excess returns: Newey-West t (3 lags), block-bootstrap 90% interval for the annualised excess
            return (blocks of 6 months, 2,000 draws, fixed seed), Benjamini-Hochberg q-values across every economy x
            strategy x methodology x rebalance variant tested; early/late halves, rolling 12/36/60 months, by regime,
            deterioration flags (recent 36-month IR negative while the full sample is positive; CUSUM on excess).
SAFEGUARDS  country-level instruments only (no index-membership look-ahead); survivorship: the ETF list is today's
            (markets whose ETF closed are absent) and each series starts at its ETF's launch; revised CLI and IMF data
            are flagged on every record; outcomes used to judge classifications are final (revised) data by design.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date
from pathlib import Path

import numpy as np

from .forecast import add_months, annual, growth_phase, liquidity, monthly
from .history import clean, read_json, write_json_atomic
from .model_governance import bh, cusum_alarm, tcdf

VERSION = "regime-bt-1.0"
PARAMS = {"cli_lag_months": 2, "policy_lag_months": 1, "imf_cpi_available_month": 4, "weights": {"expansion": 1.0, "recovery": 1.0, "slowdown": 0.6, "contraction": 0.3},
          "policy_cut": 0.2, "passive_equity": 0.75, "cost_bps": 10.0, "vol_window": 12, "vol_ref_years": 20, "bootstrap": {"draws": 2000, "block": 6, "seed": 7}}
STRATS = ("phase", "phase_policy")
METHODS = ("fixed", "vol_scaled")
REBAL = ("M", "Q")


def _ym(d: str) -> str:
    return d[:7]


def equity_series(panel: dict) -> dict[str, dict[str, float]]:
    out = {}
    for k, s in (panel.get("series") or {}).items():
        if k.startswith("YF:"):
            out[k.split(":")[2]] = {o[0][:7]: float(o[1]) for o in s["obs"] if o[1]}
    return out


def tbill(store: dict | None) -> dict[str, float]:
    """monthly T-bill yield (annual %, month average of the daily series) - market data, not revised"""
    try:
        obs = store["series"]["DGS3MO"]["obs"]
    except (TypeError, KeyError):
        return {}
    acc = {}
    for o in obs:
        if o[1] is not None:
            acc.setdefault(o[0][:7], []).append(float(o[1]))
    return {m: float(np.mean(v)) for m, v in acc.items()}


# ------------------------------------------------------------------ point-in-time classification
def classify(panel: dict, iso: str, t: str, cli: list, pol: list, cpi: list) -> dict | None:
    known = [x for x in cli if add_months(x[0], PARAMS["cli_lag_months"]) <= t]
    g = growth_phase(known)
    if not g:
        return None
    rates = [x for x in pol if add_months(x[0], PARAMS["policy_lag_months"]) <= t]
    liq = liquidity(rates) if rates else None
    y, mo = int(t[:4]), int(t[5:7])
    last_cpi_year = y - 1 if mo >= PARAMS["imf_cpi_available_month"] else y - 2
    cv = dict(cpi)
    infl = None
    if last_cpi_year in cv and last_cpi_year - 1 in cv:
        cur, prev = cv[last_cpi_year], cv[last_cpi_year - 1]
        infl = {"cpi": cur, "year": last_cpi_year, "direction": "rising" if cur - prev > 0.3 else "falling" if cur - prev < -0.3 else "stable",
                "level": "high" if cur > 4 else "low" if cur < 1 else "moderate"}
    ev = [{"indicator": "OECD CLI", "value": g["cli"], "change_3m": g["cli_3m_change"], "as_of": g["as_of"], "quality": "revised (look-ahead risk)"}]
    if liq:
        ev.append({"indicator": "policy rate", "value": liq["policy_rate"], "change_6m": liq["change_6m"], "as_of": liq["as_of"], "quality": "BIS (rarely revised)"})
    if infl:
        ev.append({"indicator": "CPI inflation (annual)", "value": infl["cpi"], "as_of": str(infl["year"]), "quality": "IMF (revised)"})
    return {"month": t, "phase": g["phase"], "confidence": g["confidence"], "liquidity": (liq or {}).get("regime"), "inflation": infl,
            "evidence": ev, "invalidation": g["invalidation"]}


def us_pit(store: dict | None, t: str) -> dict | None:
    """US classification from ALFRED first releases only (what was actually published by the end of month t)"""
    if not store:
        return None
    from .pit import PIT
    P = PIT(store)
    asof = f"{add_months(t, 1)}-01"
    pay = P.known("PAYEMS", asof) if P.has("PAYEMS") else []
    if len(pay) < 140:
        return None
    lv = [v for _, v in pay]
    yoy = [lv[i] / lv[i - 12] - 1 for i in range(12, len(lv))]
    trend = float(np.median(yoy[-120:]))
    above, mom = yoy[-1] >= trend, yoy[-1] - yoy[-4] >= 0
    phase = ("expansion" if mom else "slowdown") if above else ("recovery" if mom else "contraction")
    core = P.known("CPILFESL", asof) if P.has("CPILFESL") else []
    infl = core[-1][1] / core[-13][1] - 1 if len(core) > 13 else None
    return {"phase": phase, "evidence": [{"indicator": "payrolls y/y (first release)", "value": round(yoy[-1] * 100, 2), "trend": round(trend * 100, 2), "as_of": pay[-1][0][:7], "quality": "first release (ALFRED)"}]
            + ([{"indicator": "core CPI y/y (first release)", "value": round(infl * 100, 2), "as_of": core[-1][0][:7], "quality": "first release (ALFRED)"}] if infl is not None else [])}


# ------------------------------------------------------------------ simulation and statistics
def equity_weight(rec: dict, strat: str) -> float:
    w = PARAMS["weights"][rec["phase"]]
    if strat == "phase_policy" and rec.get("liquidity") and "tightening" in rec["liquidity"] and rec["phase"] in ("slowdown", "contraction"):
        w -= PARAMS["policy_cut"]
    return max(0.0, w)


def simulate(months: list[str], recs: dict, eq: dict, rf: dict, strat: str, method: str, rebal: str) -> dict | None:
    """weights decided at month-end t earn month t+1's return"""
    rows, w_prev = [], None
    rets_hist = []
    vols = []
    for t in months:
        t1 = add_months(t, 1)
        if t not in recs or t not in eq or t1 not in eq:
            continue
        r_eq = eq[t1] / eq[t] - 1
        r_cash = (rf.get(t1, rf.get(t, 0.0)) or 0.0) / 1200
        w = equity_weight(recs[t], strat)
        past = [eq[m] for m in sorted(eq) if m <= t][-PARAMS["vol_window"] - 1:]
        vol = float(np.std(np.diff(np.log(past)), ddof=1) * math.sqrt(12)) if len(past) > 6 else None
        if vol:
            vols.append(vol)
        if method == "vol_scaled" and vol:
            ref = float(np.median(vols[-PARAMS["vol_ref_years"] * 12:]))
            w *= min(1.0, ref / vol)
        if rebal == "Q" and w_prev is not None and int(t[5:7]) % 3 != 0:
            w = w_prev
        cost = PARAMS["cost_bps"] / 1e4 * abs(w - (w_prev if w_prev is not None else w))
        r = w * r_eq + (1 - w) * r_cash - cost
        rows.append({"decided": t, "month": t1, "phase": recs[t]["phase"], "w_equity": round(w, 4), "r_equity": r_eq, "r_cash": r_cash, "cost": cost, "r": r,
                     "r_passive": PARAMS["passive_equity"] * r_eq + (1 - PARAMS["passive_equity"]) * r_cash})
        rets_hist.append(r_eq)
        w_prev = w
    return {"rows": rows} if len(rows) >= 24 else None


def nw_t(x: np.ndarray, lags: int = 3) -> float | None:
    n = len(x)
    if n < 12:
        return None
    d = x - x.mean()
    v = d @ d / n + 2 * sum((1 - k / (lags + 1)) * (d[k:] @ d[:-k]) / n for k in range(1, lags + 1))
    return float(x.mean() / math.sqrt(v / n)) if v > 0 else None


def bootstrap_ci(x: np.ndarray, draws: int, block: int, seed: int) -> list[float]:
    rng = np.random.default_rng(seed)
    n = len(x)
    out = []
    for _ in range(draws):
        idx = np.concatenate([np.arange(s, s + block) % n for s in rng.integers(0, n, n // block + 1)])[:n]
        out.append(float(np.mean(x[idx]) * 12))
    return [float(np.percentile(out, 5)), float(np.percentile(out, 95))]


def perf(r: np.ndarray, b: np.ndarray, rf: np.ndarray) -> dict:
    n = len(r)
    g, gb = np.cumprod(1 + r), np.cumprod(1 + b)
    dd = float((g / np.maximum.accumulate(g) - 1).min())
    ann = float(g[-1] ** (12 / n) - 1)
    ex = r - rf
    vol = float(r.std(ddof=1) * math.sqrt(12))
    dn = float(math.sqrt(np.mean(np.minimum(ex, 0) ** 2)) * math.sqrt(12))
    a = r - b
    te = float(a.std(ddof=1) * math.sqrt(12))
    t = nw_t(a)
    return {"months": n, "annualised": ann, "benchmark_annualised": float(gb[-1] ** (12 / n) - 1), "cumulative": float(g[-1] - 1), "benchmark_cumulative": float(gb[-1] - 1),
            "volatility": vol, "benchmark_volatility": float(b.std(ddof=1) * math.sqrt(12)), "sharpe": float(ex.mean() * 12 / vol) if vol else None,
            "sortino": float(ex.mean() * 12 / dn) if dn else None, "max_drawdown": dd, "benchmark_max_drawdown": float((gb / np.maximum.accumulate(gb) - 1).min()),
            "calmar": ann / -dd if dd < 0 else None, "excess_annualised": float(a.mean() * 12), "tracking_error": te,
            "information_ratio": float(a.mean() * 12 / te) if te else None, "hit_rate": float(np.mean(a > 0)), "t_nw": t,
            "p_one_sided": (1 - tcdf(t, n - 1)) if t is not None else None}


def evaluate(sim: dict, bench: str) -> dict:
    R = sim["rows"]
    r = np.array([x["r"] for x in R])
    b = np.array([x["r_equity"] if bench == "local" else x["r_passive"] for x in R])
    rf = np.array([x["r_cash"] for x in R])
    a = r - b
    out = perf(r, b, rf)
    bs = PARAMS["bootstrap"]
    out["excess_ci90"] = bootstrap_ci(a, bs["draws"], bs["block"], bs["seed"]) if len(a) >= 36 else None
    out["turnover_annual"] = float(np.mean([abs(R[i]["w_equity"] - R[i - 1]["w_equity"]) for i in range(1, len(R))]) * 12) if len(R) > 1 else 0.0
    out["costs_annual"] = float(np.mean([x["cost"] for x in R]) * 12)
    h = len(a) // 2
    out["halves"] = {"early": {"from": R[0]["month"], "excess": float(a[:h].mean() * 12), "t": nw_t(a[:h])}, "late": {"from": R[h]["month"], "excess": float(a[h:].mean() * 12), "t": nw_t(a[h:])}}
    out["rolling_latest"] = {f"{w}m": float(np.prod(1 + r[-w:]) / np.prod(1 + b[-w:]) - 1) if len(r) >= w else None for w in (12, 36, 60)}
    by = {}
    for ph in PARAMS["weights"]:
        m = [i for i, x in enumerate(R) if x["phase"] == ph]
        if m:
            by[ph] = {"months": len(m), "excess_annualised": float(a[m].mean() * 12), "equity_weight": float(np.mean([R[i]["w_equity"] for i in m])),
                      "equity_return_annualised": float(np.mean([R[i]["r_equity"] for i in m]) * 12)}
    out["by_regime"] = by
    # attribution vs the local equity benchmark: allocation (timing out of equity) and costs; currency is inside the USD ETF return
    out["attribution"] = {"allocation_timing": float(np.sum([(x["w_equity"] - 1) * (x["r_equity"] - x["r_cash"]) for x in R]) / len(R) * 12),
                          "costs": -out["costs_annual"], "by_regime_decision": {ph: v["excess_annualised"] * v["months"] / len(R) for ph, v in by.items()}}
    w36 = a[-36:]
    full_ir, rec_ir = out["information_ratio"], (float(w36.mean() / w36.std(ddof=1) * math.sqrt(12)) if len(w36) == 36 and w36.std() > 0 else None)
    alarm = cusum_alarm(r, b)
    out["deterioration"] = {"recent_36m_ir": rec_ir, "full_ir": full_ir, "cusum_alarm_month": R[alarm]["month"] if alarm is not None else None,
                            "warning": bool(full_ir and full_ir > 0 and rec_ir is not None and rec_ir < 0) or alarm is not None}
    return out


def accuracy(recs: list[dict], panel: dict, iso: str) -> dict:
    """were the classifications useful as descriptions of what followed? (outcomes are final revised data by design)"""
    gdp, _ = annual(panel, f"IMF:NGDP_RPCH:{iso}")
    lur, _ = annual(panel, f"IMF:LUR:{iso}")
    cpi, _ = annual(panel, f"IMF:PCPIPCH:{iso}")
    G, U, C = dict(gdp), dict(lur), dict(cpi)
    rows = []
    for r in recs:
        y1 = int(add_months(r["month"], 12)[:4])
        if y1 in G:
            rows.append((r, G[y1], (U.get(y1) - U.get(y1 - 1)) if y1 in U and y1 - 1 in U else None, (C.get(y1) - C.get(y1 - 1)) if y1 in C and y1 - 1 in C else None))
    if len(rows) < 24:
        return {"status": "insufficient outcomes"}
    base = float(np.mean([x[1] for x in rows]))
    by = {}
    for ph in PARAMS["weights"]:
        xs = [x for x in rows if x[0]["phase"] == ph]
        if xs:
            by[ph] = {"months": len(xs), "next_year_gdp": float(np.mean([x[1] for x in xs])), "recession_rate": float(np.mean([x[1] < 0 for x in xs])),
                      "unemployment_change": float(np.nanmean([x[2] for x in xs if x[2] is not None])) if any(x[2] is not None for x in xs) else None}
    warn = [x for x in rows if x[0]["phase"] in ("slowdown", "contraction")]
    calm = [x for x in rows if x[0]["phase"] in ("expansion", "recovery")]
    rec_years = {y for y, v in G.items() if v < 0}
    tp = sum(1 for x in warn if x[1] < 0)
    fn = sum(1 for x in calm if x[1] < 0)
    fp = len(warn) - tp
    dirs = [x for x in rows if x[0].get("inflation") and x[3] is not None and x[0]["inflation"]["direction"] != "stable"]
    infl_hit = float(np.mean([(x[3] > 0) == (x[0]["inflation"]["direction"] == "rising") for x in dirs])) if dirs else None
    phases = [r["phase"] for r in recs]
    flips = sum(1 for a, b in zip(phases, phases[1:]) if a != b)
    gw, gc = [x[1] for x in warn], [x[1] for x in calm]
    diff = float(np.mean(gc) - np.mean(gw)) if gw and gc else None
    se = math.sqrt(np.var(gw, ddof=1) / len(gw) + np.var(gc, ddof=1) / len(gc)) if len(gw) > 2 and len(gc) > 2 else None
    return {"months_scored": len(rows), "base_next_year_gdp": base, "by_phase": by,
            "growth_separation": {"calm_minus_warning_gdp": diff, "t": diff / se if se else None, "note": "overlapping monthly observations: t overstates independent evidence"},
            "recession": {"years": sorted(rec_years), "warning_months_followed_by_recession": tp, "false_positive_months": fp, "missed_recession_months": fn,
                          "precision": tp / len(warn) if warn else None, "base_rate": float(np.mean([x[1] < 0 for x in rows]))},
            "inflation_direction_hit_rate": infl_hit, "inflation_tests": len(dirs),
            "stability": {"phase_changes": flips, "changes_per_year": flips / len(phases) * 12, "average_spell_months": len(phases) / (flips + 1)}}


def build(docs: Path, today: str | None = None) -> dict:
    docs = Path(docs)
    today = today or date.today().isoformat()
    panel = read_json(docs / "research/global/macro_panel.json", None) or {}
    store = read_json(docs / "research/pit/macro.json", None)
    eqs, rf = equity_series(panel), tbill(store)
    out_dir = docs / "research/regime_backtest" / VERSION
    out_dir.mkdir(parents=True, exist_ok=True)
    end = add_months(today[:7], -1)
    results, pv, econ = {}, {}, {}
    for iso in sorted(eqs):
        cli = monthly(panel, f"OECD:CLI:{iso}")
        if not cli:
            econ[iso] = {"status": "excluded", "reason": "no OECD composite leading indicator for this economy"}
            continue
        pol = monthly(panel, f"BIS:CBPOL:{iso}")
        cpi, _ = annual(panel, f"IMF:PCPIPCH:{iso}")
        eq = eqs[iso]
        start = max(min(eq), add_months(cli[0][0], 8))
        months, m = [], start
        while m <= end:
            months.append(m)
            m = add_months(m, 1)
        old = read_json(out_dir / f"{iso}.json", None) or {}
        stored = {r["month"]: r for r in old.get("records", [])}
        recs, drift = {}, 0
        for t in months:
            new = classify(panel, iso, t, cli, pol, cpi)
            if t in stored:
                recs[t] = stored[t]                                            # permanent: never rewritten
                drift += bool(new and new["phase"] != stored[t]["phase"])
            elif new:
                if iso == "USA":
                    new["us_first_release"] = us_pit(store, t)
                recs[t] = new
        rl = [recs[t] for t in months if t in recs]
        for r in rl:                                                            # forward-looking estimates available at the time
            past = [x for x in rl if x["month"] < r["month"] and add_months(x["month"], 1) in eq and x["month"] in eq and add_months(x["month"], 1) <= r["month"]]
            same = [eq[add_months(x["month"], 1)] / eq[x["month"]] - 1 for x in past if x["phase"] == r["phase"]]
            r.setdefault("estimates_at_time", {"equity_return_in_phase_annualised": float(np.mean(same) * 12) if len(same) >= 12 else None,
                                                "months_of_evidence": len(same), "basis": "historical mean in this phase, data before the month only"})
            r.setdefault("rationale", f"{r['phase']} (CLI {r['evidence'][0]['value']:.2f}, 3-month change {r['evidence'][0]['change_3m']:+.2f}); {r.get('liquidity') or 'policy rate n/a'}; "
                                      f"phase strategy holds {PARAMS['weights'][r['phase']]:.0%} equities.")
        variants, base_rows = {}, None
        for s in STRATS:
            for meth in METHODS:
                for rb in REBAL:
                    sim = simulate(months, recs, eq, rf, s, meth, rb)
                    if not sim:
                        continue
                    key = f"{s}|{meth}|{rb}"
                    ev_l, ev_p = evaluate(sim, "local"), evaluate(sim, "passive")
                    variants[key] = {"vs_local": ev_l, "vs_passive": ev_p, "start": sim["rows"][0]["month"],
                                     "w": [x["w_equity"] for x in sim["rows"]], "r": [round(x["r"], 5) for x in sim["rows"]]}
                    base_rows = base_rows or sim["rows"]
                    pv[f"{iso}|{key}|local"] = ev_l["p_one_sided"]
                    pv[f"{iso}|{key}|passive"] = ev_p["p_one_sided"]
        if iso == "USA":
            alt = {t: {**recs[t], "phase": recs[t]["us_first_release"]["phase"]} for t in recs if (recs[t].get("us_first_release") or {}).get("phase")}
            sim = simulate(months, alt, eq, rf, "phase", "fixed", "M")
            if sim:
                same = sum(1 for t in alt if alt[t]["phase"] == recs[t]["phase"])
                ev = evaluate(sim, "local")
                variants["first_release_check"] = {"vs_local": {k: ev[k] for k in ("months", "excess_annualised", "information_ratio", "t_nw", "max_drawdown")},
                                                   "agreement_with_revised_cli": same / len(alt), "months": len(alt),
                                                   "note": "the same strategy driven only by ALFRED first releases (payrolls, core CPI). It differs from the CLI version in both indicator and vintage, so the gap bounds, but does not isolate, the effect of revisions"}
        acc = accuracy(rl, panel, iso)
        doc = {"iso3": iso, "model_version": VERSION, "params": PARAMS, "generated": today, "instrument": next(k for k in panel["series"] if k.startswith("YF:") and k.endswith(iso)),
               "records": rl, "revision_drift_months": drift,
               "monthly": {"month": [x["month"] for x in base_rows or []], "phase": [x["phase"] for x in base_rows or []],
                           "r_equity": [round(x["r_equity"], 5) for x in base_rows or []], "r_cash": [round(x["r_cash"], 5) for x in base_rows or []],
                           "r_passive": [round(x["r_passive"], 5) for x in base_rows or []]}, "accuracy": acc, "variants": variants,
               "disclosures": ["CLI and IMF histories are today's revised vintages (look-ahead risk); policy rates and prices are not revised",
                               "survivorship: today's ETF list; the series starts at the ETF's launch", "returns are USD (the ETF includes currency moves)"]}
        write_json_atomic(out_dir / f"{iso}.json", clean(doc))
        econ[iso] = {"status": "ok", "months": len(rl), "start": rl[0]["month"] if rl else None, "revision_drift_months": drift}
        results[iso] = {k: {"vs_local": {kk: v["vs_local"].get(kk) for kk in ("months", "excess_annualised", "information_ratio", "t_nw", "max_drawdown", "benchmark_max_drawdown", "sharpe", "excess_ci90")},
                            "vs_passive": {kk: v["vs_passive"].get(kk) for kk in ("excess_annualised", "information_ratio", "t_nw")}} for k, v in variants.items() if "|" in k}
    q = _qvalues(pv)
    for iso, vs in results.items():
        for k, v in vs.items():
            v["vs_local"]["q"] = q.get(f"{iso}|{k}|local")
            v["vs_passive"]["q"] = q.get(f"{iso}|{k}|passive")
    tests = sum(1 for p in pv.values() if p is not None)
    summary = {"generated": today, "model_version": VERSION, "method": __doc__.strip(), "params": PARAMS, "economies": econ, "results": results,
               "multiple_testing": {"tests": tests, "significant_at_q10": sorted(bh(pv, 0.10))},
               "default_variant": "phase|fixed|M"}
    write_json_atomic(out_dir / "summary.json", clean(summary))
    write_json_atomic(docs / "research/regime_backtest/latest.json", {"version": VERSION, "path": f"research/regime_backtest/{VERSION}/"})
    return {"economies": sum(1 for e in econ.values() if e["status"] == "ok"), "tests": tests, "significant": len(summary["multiple_testing"]["significant_at_q10"])}


def _qvalues(p: dict) -> dict:
    ok = sorted((v, k) for k, v in p.items() if v is not None)
    m, q, prev = len(ok), {}, 1.0
    for i in range(m, 0, -1):
        v, k = ok[i - 1]
        prev = min(prev, v * m / i)
        q[k] = prev
    return q


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", type=Path, default=Path("docs"))
    print(json.dumps(build(ap.parse_args().docs)))


if __name__ == "__main__":
    main()
