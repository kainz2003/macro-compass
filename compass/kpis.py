"""Phase 6B: Industry Fundamentals & Financial Health (company profile).

For each company: which ratios matter in its industry and why (KPI catalogue), how it compares with comparable peers
(company / peer median / percentile / assessment, peer-relative kept separate from absolute quality), 3-, 5- and
10-year trends from dated SEC history, a short interpretation in which every sentence quotes a measured value, and an
Earnings Quality block built around accruals (research indicator, not part of any score).

KPIs come from two places: the stock-v2 metric catalogue (metrics.CATALOG, already peer-scored by stockscore) and a few
extra industry KPIs computed here (inventory days, FCF conversion, bank credit quality). Nothing is estimated: a KPI
without data is listed as missing, and KPIs with no reliable free source are listed as unavailable.
"""
from __future__ import annotations

import math

import numpy as np

from . import config
from . import financials as fm
from . import metrics as mt
from .stockscore import LEVELS, SCOPE_LEVELS, USABLE, percentile

# Why each KPI matters (economic significance), for the stock-v2 metrics and the extra KPIs.
SIGNIFICANCE = {
    "roe": "Profit generated per unit of shareholders' capital; the core value driver for financials and regulated utilities.",
    "rotce": "Return on the equity that actually absorbs losses (goodwill excluded); the standard bank profitability yardstick.",
    "roic": "Operating return on all capital invested; value is created only when it exceeds the cost of capital.",
    "gross_margin": "Pricing power and production cost position before overheads.",
    "op_margin": "Profitability after operating costs; shows cost discipline and operating leverage.",
    "fcf_margin": "Share of revenue that becomes cash after reinvestment; funds dividends, buybacks and debt reduction.",
    "ebitda_margin": "Cash-cost position for capital-heavy and commodity businesses (proxy for unit costs).",
    "sbc_to_revenue": "Stock pay is a real cost that dilutes owners even when adjusted earnings exclude it.",
    "dilution": "Growth in the diluted share count transfers value away from existing shareholders.",
    "earnings_variability": "Unstable earnings raise risk and make current earnings a poor guide to value.",
    "rev_growth": "Scale and demand momentum; worth more when margins and returns hold up.",
    "eps_growth": "Growth in owners' earnings per share after dilution.",
    "premium_growth": "Insurance franchise growth from pricing and exposure.",
    "ffo_growth": "Growth in recurring REIT cash earnings.",
    "earnings_yield": "Earnings per unit of market value (inverse P/E); higher means cheaper on current profits.",
    "fwd_earnings_yield": "Expected earnings per unit of price (analyst estimate).",
    "normalized_earnings_yield": "Valuation on average earnings over the cycle; avoids paying for peak profits.",
    "fcf_yield": "Free cash flow per unit of market value; cash return available to owners.",
    "ebitda_ev": "Operating cash earnings per unit of enterprise value, comparable across capital structures.",
    "ev_sales_yield": "Revenue per unit of enterprise value, for businesses without meaningful profits yet.",
    "book_yield": "Book value per unit of price (inverse P/B); relevant where book value reflects earning assets.",
    "tangible_book_yield": "Tangible book per unit of price (inverse P/TBV), the main bank valuation anchor.",
    "ffo_yield": "Recurring REIT cash earnings per unit of price (inverse P/FFO).",
    "net_debt_ebitda": "Years of operating cash earnings needed to repay net debt; the main solvency gauge for operating companies.",
    "interest_coverage": "How comfortably operating profit covers interest; falls fast when rates or earnings move.",
    "equity_to_assets": "Loss-absorbing capital relative to the balance sheet.",
    "capital_ratio": "Regulatory capital against risk-weighted assets; determines capacity to grow and pay out.",
    "cash_runway": "Years a cash-burning company can operate before needing new financing.",
    "nii_to_assets": "Spread income earned on the balance sheet (proxy for net interest margin).",
    "cost_of_risk": "Credit losses provisioned per unit of loans; rises first in a downturn.",
    "efficiency_ratio": "Operating cost per unit of revenue for a bank; lower is better.",
    "loss_ratio": "Claims per unit of premiums; the core of underwriting profitability.",
    "inventory_trend": "Inventory building faster than sales often precedes write-downs and price cuts.",
    "rpo_coverage": "Contracted future revenue relative to current revenue (backlog / recurring revenue proxy).",
    "mom_12_1": "Medium-term price trend, a documented return predictor.",
    "mom_6m": "Shorter-term price trend.",
    "rnd_intensity": "Investment in future products; context, not better or worse by itself.",
    "capex_intensity": "Reinvestment needed to sustain and grow the asset base.",
    "inventory_days": "Days of cost of sales held as inventory; rising days tie up cash and signal weaker demand.",
    "fcf_conversion": "Free cash flow per unit of net income; low conversion means profits are not turning into cash.",
    "npl_ratio": "Non-accrual (non-performing) loans per unit of loans; the stock of problem credit.",
    "nco_ratio": "Net charge-offs per unit of loans; realised credit losses.",
    "accruals": "Earnings not backed by operating cash flow, scaled by assets; high accruals signal lower earnings quality.",
}

# id: (label, direction, unit, formula, applies_to archetypes, anchors(poor, good) or None, limitations)
EXTRA = {
    "inventory_days": ("Inventory days", -1, "days", "Inventory / TTM cost of revenue x 365",
                       {"semiconductors", "hardware", "staples", "discretionary", "industrials", "chemicals", "healthcare", "pharma"}, (150, 45),
                       "Cost-of-revenue tags differ; seasonal year-ends distort it."),
    "fcf_conversion": ("FCF conversion", 1, "ratio", "(Operating cash flow - capex) / net income, when net income > 0",
                       {"software", "semiconductors", "hardware", "internet_media", "telecom", "pharma", "healthcare", "staples",
                        "discretionary", "industrials", "chemicals"}, (0.5, 1.0), "Undefined for loss-makers; working-capital swings."),
    "npl_ratio": ("Non-performing loans / loans", -1, "ratio", "Non-accrual loans / loans", {"bank"}, (0.02, 0.005),
                  "Non-accrual tagging differs across banks; not tagged by all."),
    "nco_ratio": ("Net charge-offs / loans", -1, "ratio", "TTM net charge-offs / loans", {"bank"}, (0.01, 0.002),
                  "Tag coverage varies; CECL changed timing of provisions versus charge-offs."),
}
EXTRA_UNAVAILABLE = {
    "industrials": ["order backlog (RPO used where reported)", "organic growth (acquisitions and currency not stripped)"],
    "staples": ["organic growth", "pricing power (price / volume split)"],
    "discretionary": ["organic growth", "same-store sales"],
    "utility": ["regulated asset base", "allowed returns"],
    "semiconductors": ["cyclical earnings exposure beyond earnings variability"],
}


def catalogue() -> list[dict]:
    """Full KPI catalogue: stock-v2 metrics plus extra industry KPIs, with formula, units, direction, economic
    significance, applicability, source, reference range and limitations."""
    out = []
    used_by = {}
    for a, spec in config.ARCHETYPES.items():
        for m in spec["metrics"] + mt.INFORMATIONAL:
            used_by.setdefault(m, set()).add(a)
    for k, c in mt.CATALOG.items():
        if c["factor"] == "experimental" and k != "accruals":
            continue
        out.append({"id": k, "label": c["label"], "formula": c["definition"], "unit": c["unit"], "direction": c["direction"],
                    "significance": SIGNIFICANCE.get(k, ""), "applies_to": sorted(used_by.get(k, set())) or ("research indicator" if k == "accruals" else []),
                    "source": c["source"], "reference_range": c["anchors"], "limitations": c["limitations"], "kind": "stock-v2 metric"})
    for k, (lab, d, u, formula, apps, anc, lim) in EXTRA.items():
        out.append({"id": k, "label": lab, "formula": formula, "unit": u, "direction": d, "significance": SIGNIFICANCE[k],
                    "applies_to": sorted(apps), "source": "sec", "reference_range": anc, "limitations": lim, "kind": "industry KPI"})
    return out


# ------------------------------------------------------------------ extra KPI values
def extra_values(I: dict, archetype: str) -> dict:
    fl, ins = I["flow"], I["inst"]
    out = {}
    if archetype in EXTRA["inventory_days"][4] and ins.get("inventory") is not None and (fl.get("cost_of_revenue") or 0) > 0:
        out["inventory_days"] = ins["inventory"] / fl["cost_of_revenue"] * 365
    if archetype in EXTRA["fcf_conversion"][4] and fl.get("ocf") is not None and fl.get("capex") is not None and (fl.get("net_income") or 0) > 0:
        out["fcf_conversion"] = (fl["ocf"] - fl["capex"]) / fl["net_income"]
    if archetype == "bank" and ins.get("loans"):
        if ins.get("nonaccrual_loans") is not None:
            out["npl_ratio"] = ins["nonaccrual_loans"] / ins["loans"]
        if fl.get("net_charge_offs") is not None:
            out["nco_ratio"] = fl["net_charge_offs"] / ins["loans"]
    return out


def peer_stats(values: dict, groups: dict, t: str, scope: str = "archetype", direction: int = 1) -> dict | None:
    """Percentile and median within the narrowest group (industry, archetype, sector, universe up to `scope`) holding
    >= min_peers values; None when no comparable group is large enough."""
    if t not in values:
        return None
    allowed = LEVELS[:SCOPE_LEVELS[scope]]
    for lv in allowed:
        peers = [u for u in values if groups[u][lv] == groups[t][lv]]
        if len(peers) >= config.STOCK_V2["min_peers"]:
            v = np.array([values[u] for u in peers], float)
            fin = v[np.isfinite(v)]
            return {"level": lv, "n": len(peers), "median": float(np.median(fin)) if len(fin) else None,
                    "pct": round(percentile(np.round(v, 10), round(float(values[t]), 10), direction), 1)}   # float noise is a tie
    return None


def assessment(pct: float | None, absolute: float | None) -> str:
    """Peer-relative label, tempered by absolute quality so the best of a weak group is not called strong."""
    if pct is None and absolute is None:
        return "no comparable peers"
    if pct is None:
        return "strong (absolute)" if absolute >= 67 else "weak (absolute)" if absolute <= 33 else "average (absolute)"
    if pct >= 67 and (absolute is None or absolute >= 40):
        return "strong"
    if pct <= 33 or (absolute is not None and absolute < 20):
        return "weak"
    return "average"


def abs_label(a):
    return None if a is None else ("good" if a >= 67 else "poor" if a <= 33 else "fair")


def abs_score(anchors, x):
    if not anchors or x is None or (isinstance(x, float) and math.isinf(x)):
        return None
    p, g = anchors
    return float(np.clip(100 * (x - p) / (g - p), 0, 100))


# ------------------------------------------------------------------ trends
TREND_DEFS = {   # id: (label, direction, archetypes or None = all non-financial, unit)
    "gross_margin": ("Gross margin", 1, None, "ratio"), "op_margin": ("Operating margin", 1, None, "ratio"),
    "roe": ("Return on equity", 1, "all", "ratio"), "roic": ("Return on invested capital", 1, None, "ratio"),
    "net_debt_ebitda": ("Net debt / EBITDA", -1, None, "x"), "fcf_conversion": ("FCF conversion", 1, None, "ratio"),
    "accruals": ("Accruals / assets", -1, None, "ratio"), "dilution": ("Diluted share growth", -1, "all", "ratio"),
    "cost_of_risk": ("Credit cost (provision / loans)", -1, {"bank"}, "ratio"), "equity_to_assets": ("Equity / assets", 1, {"bank", "insurer"}, "ratio"),
}
_FIN = {"bank", "insurer", "financial_services"}


def annual_series(hist: dict, asof: str | None = None) -> dict[str, list[tuple[str, float]]]:
    """Fiscal-year KPI series from dated SEC history (latest version of each year, or as known on `asof`)."""
    A = {k: dict(fm.annual_values(hist, k, asof)) for k in ("revenue", "gross_profit", "operating_income", "net_income", "ocf", "capex", "da",
                                                            "provision", "shares_diluted")}
    inst = {k: dict(mt._instant_series(hist, k, asof)) for k in ("equity", "assets", "cash", "debt_combined", "debt_long_term", "debt_noncurrent",
                                                                 "debt_current", "short_borrowings", "loans")}
    ends = sorted(A["revenue"]) or sorted(A["net_income"])
    S = {k: [] for k in TREND_DEFS}
    prev = None
    for e in ends:
        r, ni, oi = A["revenue"].get(e), A["net_income"].get(e), A["operating_income"].get(e)
        eq = inst["equity"].get(e)
        if r and r > 0:
            if A["gross_profit"].get(e) is not None:
                S["gross_margin"].append((e, A["gross_profit"][e] / r))
            if oi is not None:
                S["op_margin"].append((e, oi / r))
        if ni is not None and eq and prev and inst["equity"].get(prev) and eq > 0 and inst["equity"][prev] > 0:
            S["roe"].append((e, ni / ((eq + inst["equity"][prev]) / 2)))
        d = mt.total_debt({k: inst[k].get(e) for k in ("debt_combined", "debt_long_term", "debt_noncurrent", "debt_current", "short_borrowings")}, {})
        debt = d["value"] if d else None
        cash = inst["cash"].get(e)
        if oi is not None and eq is not None and debt is not None and (eq + debt - (cash or 0)) > 0:
            S["roic"].append((e, oi * (1 - mt.TAX) / (eq + debt - (cash or 0))))
        if debt is not None and oi is not None and A["da"].get(e) is not None and (oi + A["da"][e]) > 0:
            S["net_debt_ebitda"].append((e, (debt - (cash or 0)) / (oi + A["da"][e])))
        if A["ocf"].get(e) is not None and A["capex"].get(e) is not None and ni and ni > 0:
            S["fcf_conversion"].append((e, (A["ocf"][e] - A["capex"][e]) / ni))
        a0, a1 = inst["assets"].get(prev) if prev else None, inst["assets"].get(e)
        if ni is not None and A["ocf"].get(e) is not None and a0 and a1:
            S["accruals"].append((e, (ni - A["ocf"][e]) / ((a0 + a1) / 2)))
        if prev and A["shares_diluted"].get(e) and A["shares_diluted"].get(prev):
            S["dilution"].append((e, A["shares_diluted"][e] / A["shares_diluted"][prev] - 1))
        if A["provision"].get(e) is not None and inst["loans"].get(e):
            S["cost_of_risk"].append((e, A["provision"][e] / inst["loans"][e]))
        if eq is not None and a1:
            S["equity_to_assets"].append((e, eq / a1))
        prev = e
    return S


def trend(series: list[tuple[str, float]], years: int, direction: int, unit: str = "ratio") -> dict | None:
    """Fitted change over the window; 'stable' unless the fitted change is material (>= 5% of the mean level, with a
    floor of 0.5pp for ratios / 0.1x for multiples) AND has the same sign as the actual start-to-end change."""
    pts = series[-years:] if years else series
    if len(pts) < 3 or len(series) < min(years, 3):
        return None
    y = np.array([p[1] for p in pts], float)
    if not np.isfinite(y).all():
        return None
    x = np.arange(len(y))
    slope = float(np.polyfit(x, y, 1)[0])
    fitted = slope * (len(y) - 1)
    thr = max(0.05 * abs(np.mean(y)), 0.1 if unit == "x" else 0.005)
    material = abs(fitted) >= thr and np.sign(fitted) == np.sign(y[-1] - y[0])
    state = "stable" if not material else ("improving" if slope * direction > 0 else "deteriorating")
    return {"years": len(pts), "from": pts[0][0], "to": pts[-1][0], "start": float(y[0]), "end": float(y[-1]), "slope_per_year": slope, "state": state}


def trends(hist: dict, archetype: str) -> dict:
    S = annual_series(hist)
    out = {}
    for k, (lab, d, apps, unit) in TREND_DEFS.items():
        if apps is None and archetype in _FIN:
            continue
        if isinstance(apps, set) and archetype not in apps:
            continue
        s = S[k]
        if not s:
            out[k] = {"label": lab, "unit": unit, "series": [], "note": "no filed data"}
            continue
        out[k] = {"label": lab, "unit": unit, "direction": d, "series": [[e, round(v, 6)] for e, v in s[-10:]],
                  **{f"y{n}": trend(s, n, d, unit) for n in (3, 5, 10)}}
    return out


# ------------------------------------------------------------------ profile assembly
def _fmt(v, unit):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return "n/a"
    return {"ratio": f"{v * 100:.1f}%", "return": f"{v * 100:.1f}%", "x": f"{v:.1f}x", "days": f"{v:.0f} days", "years": f"{v:.1f} years"}.get(unit, f"{v:.3g}")


def build_all(v2: dict, inputs: dict, rows: list[dict], histories: dict, research: dict | None) -> dict:
    """v2 = stockscore records, inputs = metrics inputs per ticker (live), histories = SEC histories."""
    groups = {r["ticker"]: {"industry": r.get("industry") or "?" + r["ticker"], "archetype": v2[r["ticker"]]["archetype"],
                            "sector": r.get("sector"), "universe": "all"} for r in rows if r["ticker"] in v2}
    extras = {t: extra_values(inputs[t], v2[t]["archetype"]) for t in groups if t in inputs}
    ex_vals = {k: {t: e[k] for t, e in extras.items() if k in e} for k in EXTRA}
    acc_vals = {t: v["experimental"]["accruals"]["value"] for t, v in v2.items()
                if (v.get("experimental", {}).get("accruals") or {}).get("status") == "reported"}
    out = {}
    for t in groups:
        r = v2[t]
        a = r["archetype"]
        table = []
        for m in r["metrics"]:
            if m.get("factor") in (None, "momentum") and m["id"] not in ("rnd_intensity", "capex_intensity"):
                continue
            usable = m.get("status") in USABLE and m.get("value") is not None
            ab = m.get("absolute") if usable else None
            table.append({"id": m["id"], "label": m["label"], "unit": m["unit"], "value": m.get("value") if usable else None,
                          "status": m.get("status"), "peer_median": m.get("peer_median"), "peer_pct": m.get("peer_pct"),
                          "peer_level": m.get("peer_level"), "peer_n": m.get("peer_n"), "absolute": ab, "absolute_label": abs_label(ab),
                          "assessment": assessment(m.get("peer_pct"), ab) if usable and m.get("factor") else ("context" if usable else "missing"),
                          "period_end": m.get("period_end"), "filed": m.get("filed"), "source": m.get("source"), "note": m.get("note"),
                          "significance": SIGNIFICANCE.get(m["id"], "")})
        for k, (lab, d, u, formula, apps, anc, lim) in EXTRA.items():
            if a not in apps:
                continue
            v = extras.get(t, {}).get(k)
            ps = peer_stats(ex_vals[k], groups, t, "archetype", d) if v is not None else None
            ab = abs_score(anc, v)
            table.append({"id": k, "label": lab, "unit": u, "value": v, "status": "reported" if v is not None else "missing",
                          "peer_median": (ps or {}).get("median"), "peer_pct": (ps or {}).get("pct"), "peer_level": (ps or {}).get("level"),
                          "peer_n": (ps or {}).get("n"), "absolute": ab, "absolute_label": abs_label(ab),
                          "assessment": assessment((ps or {}).get("pct"), ab) if v is not None else "missing", "source": "sec", "formula": formula,
                          "significance": SIGNIFICANCE[k], "note": None if v is not None else "required filings data not tagged"})
        tr = trends(histories.get(t) or {}, a)
        eq = earnings_quality(t, r, acc_vals, groups, tr.get("accruals"), inputs.get(t), research)
        out[t] = {"archetype": a, "archetype_label": r["archetype_label"], "lifecycle": r["lifecycle"], "peer_group": r["peer_group"],
                  "what_matters": config.ARCHETYPES[a]["why"], "kpis": table, "trends": tr, "earnings_quality": eq,
                  "unavailable": list(dict.fromkeys(mt.UNAVAILABLE.get(a, []) + EXTRA_UNAVAILABLE.get(a, []))), "data_state": r.get("data_state"),
                  "interpretation": interpret(r, table, tr)}
    return out


def interpret(r: dict, table: list, tr: dict) -> list[str]:
    """Short, traceable statements: each quotes the measured value, the peer median and the period."""
    S = []
    scored = [k for k in table if k.get("peer_pct") is not None and k.get("value") is not None and k["assessment"] in ("strong", "weak")]
    strong = sorted((k for k in scored if k["assessment"] == "strong"), key=lambda k: -k["peer_pct"])[:3]
    weak = sorted((k for k in scored if k["assessment"] == "weak"), key=lambda k: k["peer_pct"])[:3]
    def line(k, word):
        per = f" ({k['period_end']})" if k.get("period_end") else ""
        art = "an" if k["peer_level"][0] in "aeiou" else "a"
        return (f"{word}: {k['label']} {_fmt(k['value'], k['unit'])}{per} vs {art} {k['peer_level']} median of {_fmt(k['peer_median'], k['unit'])} "
                f"({k['peer_pct']:.0f}th percentile of {k['peer_n']}).")
    S += [line(k, "Strength") for k in strong] + [line(k, "Weakness") for k in weak]
    for k, v in tr.items():
        t5 = v.get("y5") or v.get("y3")
        if t5 and t5["state"] != "stable":
            S.append(f"{v['label']} has been {t5['state']} over {t5['years']} fiscal years: {_fmt(t5['start'], v['unit'])} ({t5['from'][:4]}) "
                     f"to {_fmt(t5['end'], v['unit'])} ({t5['to'][:4]}).")
    miss = [k["label"] for k in table if k["assessment"] == "missing"]
    if miss:
        S.append("Missing from filings data: " + ", ".join(miss[:6]) + ("…" if len(miss) > 6 else "") + ".")
    if not scored:
        S.append("Too few comparable companies with data for peer-relative statements.")
    return S


def research_summary(sr_json: dict | None) -> dict | None:
    """Accruals evidence from the real Phase 6A run (docs/research/stock_research.json), with its limits."""
    if not sr_json or sr_json.get("meta", {}).get("status") != "complete":
        return None
    f = sr_json["factor_research"]["factors"].get("accruals")
    if not f:
        return None
    H = f["horizons"].get("12") or f["horizons"].get(12) or {}
    fz = sr_json["factor_research"].get("frozen", {})
    he = (fz.get("holdout_evaluation") or {}).get("holdout (final, once)") or {}
    pe = he.get("portfolio_equal") or {}
    return {"run": sr_json["meta"]["generated"], "coverage": f.get("coverage"), "class": f["classification"]["class"],
            "validation_12m": {k: H.get("validation", {}).get(k) for k in ("mean_ic", "t_hac", "p_holm")},
            "holdout_12m": {k: H.get("holdout", {}).get(k) for k in ("mean_ic", "t_hac", "p")},
            "holdout_fm_t": (H.get("fama_macbeth", {}).get("holdout") or {}).get("t_hac"),
            "holdout_spread_annual": (H.get("spread_annual") or {}).get("holdout"),
            "frozen_portfolio_holdout": {"v2_plus_accruals_cagr": (pe.get("frozen") or {}).get("cagr"), "v2_cagr": (pe.get("v2") or {}).get("cagr")},
            "in_production_score": False,
            "limitations": ["Current-universe (survivorship-biased) US sample, 2011-2026; SEC filers only.",
                            "Strong individual-factor statistics did not translate into a better frozen stock-v2 + accruals portfolio.",
                            "Research indicator only: not part of stock-v1, stock-v2 or any recommendation weight."]}


def earnings_quality(t, r, acc_vals, groups, acc_trend, I, research) -> dict:
    x = (r.get("experimental", {}).get("accruals") or {})
    v = x.get("value") if x.get("status") == "reported" else None
    ps = peer_stats(acc_vals, groups, t, "archetype", -1) if v is not None else None
    conv = None
    if I and (I["flow"].get("net_income") or 0) > 0 and I["flow"].get("ocf") is not None:
        conv = I["flow"]["ocf"] / I["flow"]["net_income"]
    ds = (r.get("data_state") or {}).get("state")
    conf = "high" if ds == "current" and ps else "medium" if v is not None else "low"
    if v is None:
        msg = x.get("note") or ("not applicable to this business" if x.get("status") == "not_applicable" else "required filings data missing")
    else:
        msg = (f"Accruals of {v * 100:.1f}% of assets: " + ("earnings exceed operating cash flow" if v > 0 else "operating cash flow exceeds earnings")
               + (f"; {100 - ps['pct']:.0f}% of {ps['n']} {ps['level']} peers have lower accruals." if ps else "."))
    return {"accruals": v, "status": x.get("status") or "missing", "period_end": x.get("period_end"), "peer": ps,
            "cash_conversion": conv, "trend": acc_trend, "confidence": conf, "summary": msg,
            "explanation": "Accruals = (net income - operating cash flow) / average assets. Profits that are not backed by cash (rising "
                           "receivables, inventory or aggressive accounting) tend to be less persistent, so lower accruals indicate higher "
                           "earnings quality and better cash conversion.", "research": research}
