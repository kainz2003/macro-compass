"""Phase 6A metric catalogue and per-company metric computation.

Every metric documents its definition, preferred direction, unit, source, limitations, plausible range, absolute
anchors (value scored 0 -> value scored 100, used for the absolute-quality component) and the broadest peer level
at which it is still comparable (scope). Valuation uses YIELDS (E/P, FCF/P, B/P, EBITDA/EV) instead of multiples so
that losses and negative cash flow keep a meaningful order instead of producing undefined or misleading P/E values.

Sources, in order of preference:
  sec       computed from SEC Company Facts (financials.py): reported figures with period and filing date
  provider  Yahoo Finance via yfinance, already screened by Phase 2 verification (anomalous values arrive as missing)
  estimate  analyst consensus (forward EPS): cannot be verified against any filing
Statuses: verified (Phase 2 recomputed it from SEC), reported (computed from filings), approximate (filings-based but a
definitional shortcut, e.g. FFO), unverified (provider only), estimate, anomalous (outside the plausible range: kept
for display, not scored), missing, not_point_in_time (historical mode: no dated source exists).
Missing is never treated as zero.
"""
from __future__ import annotations

import math

import numpy as np

from . import financials as fin_mod

TAX = 0.21
SELF_FUNDING_YEARS = 10.0

# id: (label, factor, direction, unit, definition, source, limitations, plausible, anchors(poor, good), scope)
_C = {
    "roe": ("Return on equity", "quality", 1, "ratio", "TTM net income / average shareholders' equity (start and end of the TTM period).",
            "sec; provider fallback", "Distorted by buybacks and negative or tiny equity (then not meaningful).", (-1.0, 1.5), (0.0, 0.18), "universe"),
    "rotce": ("Return on tangible common equity", "quality", 1, "ratio", "TTM net income / (equity - goodwill - other intangibles), latest balance sheet.",
              "sec", "Uses total equity (preferred stock not removed); end-of-period denominator.", (-1.0, 1.5), (0.05, 0.18), "archetype"),
    "roic": ("Return on invested capital", "quality", 1, "ratio", "TTM operating income x (1 - 21%) / (equity + debt - cash), latest balance sheet.",
             "sec", "Statutory US tax rate assumed; leases excluded; not meaningful when invested capital <= 0.", (-1.0, 2.0), (0.03, 0.20), "universe"),
    "gross_margin": ("Gross margin", "quality", 1, "ratio", "TTM gross profit / TTM revenue.", "sec; provider fallback",
                     "Cost classification differs across companies.", (-1.0, 1.0), (0.20, 0.60), "archetype"),
    "op_margin": ("Operating margin", "quality", 1, "ratio", "TTM operating income / TTM revenue.", "sec; provider fallback",
                  "Not reported by most banks, insurers and REITs.", (-1.5, 1.0), (0.0, 0.25), "archetype"),
    "fcf_margin": ("Free-cash-flow margin", "quality", 1, "ratio", "(TTM operating cash flow - capital expenditure) / TTM revenue.",
                   "sec; provider fallback", "Capex tag may exclude capitalised software or acquired assets.", (-2.0, 1.0), (0.0, 0.20), "archetype"),
    "ebitda_margin": ("EBITDA margin (cost-position proxy)", "operating", 1, "ratio", "(TTM operating income + depreciation and amortisation) / TTM revenue.",
                      "sec", "Proxy for unit-cost position; true cash costs or AISC are not in standard filings data.", (-1.5, 1.0), (0.15, 0.45), "archetype"),
    "sbc_to_revenue": ("Stock compensation / revenue", "quality", -1, "ratio", "TTM share-based compensation / TTM revenue.", "sec",
                       "Real cost that GAAP-adjusted measures often exclude.", (0.0, 1.0), (0.20, 0.03), "archetype"),
    "dilution": ("Share-count change (1y)", "quality", -1, "ratio", "Diluted weighted-average shares, latest fiscal year / prior fiscal year - 1.",
                 "sec", "Acquisitions paid in stock show as dilution.", (-0.5, 1.0), (0.05, -0.02), "universe"),
    "earnings_variability": ("Earnings variability", "quality", -1, "ratio", "Std. dev. / mean absolute value of annual net income, last 4-6 fiscal years.",
                             "sec", "Needs >= 4 fiscal years; one-off items inflate it.", (0.0, 20.0), (1.0, 0.1), "universe"),
    "rev_growth": ("Revenue growth (1y)", "growth", 1, "ratio", "Latest fiscal-year revenue / prior fiscal year - 1 (provider: latest quarter vs year earlier).",
                   "sec; provider fallback", "Acquisitions and currency are not stripped out.", (-0.9, 5.0), (0.0, 0.15), "universe"),
    "eps_growth": ("EPS growth (1y)", "growth", 1, "ratio", "Diluted EPS, latest fiscal year / prior fiscal year - 1; undefined when the prior EPS <= 0.",
                   "sec; provider fallback", "One-off items; undefined from a loss base.", (-0.95, 10.0), (0.0, 0.15), "universe"),
    "premium_growth": ("Premium growth (1y)", "growth", 1, "ratio", "Net premiums earned, latest fiscal year / prior - 1.", "sec",
                       "Includes rate and exposure growth together.", (-0.9, 3.0), (0.0, 0.10), "archetype"),
    "ffo_growth": ("FFO growth (1y, approximate)", "growth", 1, "ratio", "Approximate FFO (net income + D&A - gains on property sales), FY vs prior FY.",
                   "sec", "Approximation of NAREIT FFO: total (not real-estate-only) D&A; gains taken only where tagged.", (-0.9, 3.0), (0.0, 0.06), "archetype"),
    "earnings_yield": ("Earnings yield (E/P)", "valuation", 1, "ratio", "TTM net income / market capitalisation (inverse of trailing P/E; negative for losses).",
                       "sec + market cap", "Cyclical peaks flatter it; see normalised yield.", (-2.0, 1.0), (0.0, 0.07), "archetype"),
    "fwd_earnings_yield": ("Forward earnings yield", "valuation", 1, "ratio", "Consensus forward EPS / price (inverse of forward P/E).",
                           "estimate", "Analyst estimate: cannot be verified; excluded when fewer than the Phase 2 minimum analysts.", (-1.0, 1.0), (0.02, 0.08), "archetype"),
    "normalized_earnings_yield": ("Normalised earnings yield", "valuation", 1, "ratio", "Average annual net income over the last 3-5 fiscal years / market cap.",
                                  "sec", "Backward-looking; ignores growth and share-count changes.", (-2.0, 1.0), (0.03, 0.08), "archetype"),
    "fcf_yield": ("Free-cash-flow yield", "valuation", 1, "ratio", "(TTM operating cash flow - capex) / market capitalisation.", "sec; provider fallback",
                  "Working-capital swings.", (-2.0, 1.0), (0.0, 0.06), "archetype"),
    "ebitda_ev": ("EBITDA / enterprise value", "valuation", 1, "ratio", "TTM EBITDA / (market cap + debt - cash).", "sec",
                  "Leases and minorities not included in EV.", (-2.0, 2.0), (0.05, 0.15), "archetype"),
    "ev_sales_yield": ("Revenue / enterprise value", "valuation", 1, "ratio", "TTM revenue / (market cap + debt - cash). For pre-profit businesses.",
                       "sec", "Ignores margins entirely.", (0.0, 20.0), (0.05, 0.30), "archetype"),
    "book_yield": ("Book-to-price", "valuation", 1, "ratio", "Shareholders' equity / market cap (inverse of P/B).", "sec", "Book value accounting differs by country.",
                   (-1.0, 10.0), (0.3, 1.0), "archetype"),
    "tangible_book_yield": ("Tangible book-to-price", "valuation", 1, "ratio", "(Equity - goodwill - intangibles) / market cap (inverse of P/TBV).",
                            "sec", "Total equity incl. preferred.", (-1.0, 10.0), (0.4, 1.0), "archetype"),
    "ffo_yield": ("FFO yield (approximate)", "valuation", 1, "ratio", "Approximate FFO / market cap (inverse of P/FFO).", "sec",
                  "See FFO growth; AFFO (maintenance capex) is not available.", (-1.0, 1.0), (0.04, 0.08), "archetype"),
    "net_debt_ebitda": ("Net debt / EBITDA", "balance", -1, "x", "(Debt - cash) / TTM EBITDA. Negative = net cash. Net debt with negative EBITDA ranks worst.",
                        "sec; provider fallback", "Leases excluded; debt tags vary (method recorded).", (-50.0, 50.0), (4.0, 0.5), "universe"),
    "interest_coverage": ("Interest coverage", "balance", 1, "x", "TTM operating income / TTM interest expense.", "sec",
                          "Not meaningful without interest expense.", (-100.0, 1000.0), (2.0, 10.0), "universe"),
    "equity_to_assets": ("Equity / assets", "balance", 1, "ratio", "Shareholders' equity / total assets (simple leverage and solvency proxy).",
                         "sec", "Not a regulatory capital measure.", (-0.5, 1.0), (0.06, 0.15), "archetype"),
    "capital_ratio": ("CET1 (or Tier 1) capital ratio", "balance", 1, "ratio", "Common equity tier 1 / risk-weighted assets; Tier 1 ratio where CET1 is not tagged.",
                      "sec", "Tagged by few filers; tag used is recorded.", (0.02, 0.6), (0.09, 0.13), "archetype"),
    "cash_runway": ("Cash runway", "balance", 1, "years", "Cash / annual free-cash-flow burn; 10 years (cap) when free cash flow is positive.",
                    "sec", "Ignores committed financing and marketable securities beyond cash.", (0.0, 10.0), (1.5, 4.0), "archetype"),
    "nii_to_assets": ("Net interest income / assets", "operating", 1, "ratio", "TTM net interest income / average total assets (proxy for net interest margin).",
                      "sec", "True NIM uses interest-earning assets.", (-0.05, 0.15), (0.01, 0.03), "archetype"),
    "cost_of_risk": ("Credit cost (provision / loans)", "operating", -1, "ratio", "TTM provision for credit losses / loans.", "sec",
                     "Provisions are forward-looking under CECL; non-performing loans are not tagged consistently.", (-0.05, 0.2), (0.015, 0.002), "archetype"),
    "efficiency_ratio": ("Efficiency ratio", "operating", -1, "ratio", "TTM non-interest expense / (net interest income + non-interest income).",
                         "sec", "Mix of businesses (wealth, markets) changes it.", (0.0, 3.0), (0.75, 0.50), "archetype"),
    "loss_ratio": ("Loss ratio", "operating", -1, "ratio", "TTM claims and benefits incurred / net premiums earned.", "sec",
                   "The combined ratio (adds expenses) is not tagged consistently; life insurers not comparable.", (0.0, 3.0), (0.80, 0.60), "archetype"),
    "inventory_trend": ("Inventory vs revenue growth", "operating", -1, "ratio", "Inventory growth minus revenue growth, latest fiscal year (inventory building ahead of sales is a warning).",
                        "sec", "Strategic stockpiling looks the same as weak demand.", (-5.0, 5.0), (0.30, -0.05), "archetype"),
    "rpo_coverage": ("Remaining performance obligations / revenue", "operating", 1, "x", "RPO (contracted, not yet recognised revenue) / TTM revenue: a recurring-revenue proxy.",
                     "sec", "Not every company reports RPO; subscription mix and retention are not available.", (0.0, 20.0), (0.5, 1.5), "archetype"),
    "mom_12_1": ("12-1 month return", "momentum", 1, "return", "Price return from 12 to 1 month ago (production definition).", "prices",
                 "Reverses around regime changes.", (-1.0, 20.0), None, "universe"),
    "mom_6m": ("6-month return", "momentum", 1, "return", "Price return over 6 months (production definition).", "prices", "", (-1.0, 20.0), None, "universe"),
    # informational: shown and kept for Phase 6B, not scored (no reliable directional relationship)
    # experimental research factors (Phase 6A): computed and tested separately, NOT part of any stock-v2 composite
    "gross_profitability": ("Gross profitability", "experimental", 1, "ratio", "Fiscal-year gross profit / average total assets (start and end of the year).",
                            "sec", "Not applicable to banks, insurers, fee-based financials and REITs (no comparable gross profit).", (-1.0, 3.0), None, "archetype"),
    "accruals": ("Accruals", "experimental", -1, "ratio", "(Fiscal-year net income - operating cash flow) / average total assets; high accruals = low earnings quality.",
                 "sec", "Not applicable to banks, insurers and fee-based financials (lending and deposit flows run through operating cash flow).", (-1.0, 1.0), None, "archetype"),
    "asset_growth": ("Asset growth", "experimental", -1, "ratio", "Total assets at fiscal year end / prior year end - 1.", "sec",
                     "Acquisitions inflate it (flagged when goodwill rises by more than 10% of prior assets); not applicable to financials, where it is loan growth.",
                     (-0.9, 10.0), None, "archetype"),
    "net_issuance_12m": ("Net share issuance (12m)", "experimental", -1, "ratio", "Split-adjusted shares outstanding now / 12 months earlier - 1 (point-in-time counts, not diluted averages).",
                         "sec (cover page / balance sheet)", "Distinct from stock-compensation dilution; stock-funded acquisitions count as issuance.", (-0.9, 5.0), None, "universe"),
    "net_issuance_36m": ("Net share issuance (36m)", "experimental", -1, "ratio", "Split-adjusted shares outstanding now / 36 months earlier - 1.", "sec (cover page / balance sheet)",
                         "As for 12m.", (-0.9, 10.0), None, "universe"),
    "rnd_intensity": ("R&D / revenue", None, 0, "ratio", "TTM research and development / TTM revenue.", "sec", "Informational: higher is neither better nor worse.", (0.0, 5.0), None, "archetype"),
    "capex_intensity": ("Capex / revenue", None, 0, "ratio", "TTM capital expenditure / TTM revenue.", "sec", "Informational; used for lifecycle classification.", (0.0, 5.0), None, "archetype"),
}
CATALOG = {k: dict(zip(("label", "factor", "direction", "unit", "definition", "source", "limitations", "plausible", "anchors", "scope"), v))
           for k, v in _C.items()}
INFORMATIONAL = ["rnd_intensity", "capex_intensity"]
EXPERIMENTAL = ["gross_profitability", "accruals", "asset_growth", "net_issuance_12m", "net_issuance_36m"]
_FIN = {"bank", "insurer", "financial_services"}
NOT_APPLICABLE = {"gross_profitability": _FIN | {"reit"}, "accruals": _FIN, "asset_growth": _FIN,
                  "net_issuance_12m": set(), "net_issuance_36m": set()}
UNAVAILABLE = {  # requested metrics with no reliable free, dated source: listed, not proxied
    "bank": ["non-performing loans (not tagged consistently)", "CET1 for filers that do not tag it"],
    "insurer": ["combined ratio", "statutory solvency (RBC)"],
    "software": ["subscription mix", "net revenue retention"],
    "semiconductors": ["cyclical earnings exposure beyond earnings variability"],
    "mining": ["production volumes", "realised prices", "cash costs / AISC", "reserve life"],
    "energy_upstream": ["production growth", "reserves and replacement", "production costs"],
    "reit": ["AFFO", "NAV discount/premium", "occupancy", "same-property NOI", "debt maturity profile"],
    "pharma": ["pipeline", "patent expiries and product concentration"],
    "biotech": ["pipeline stage"],
}


def catalog_doc() -> list[dict]:
    return [{"id": k, **{kk: vv for kk, vv in v.items()}} for k, v in CATALOG.items()]


# ------------------------------------------------------------------ inputs
def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) or math.isinf(v) else v


def inputs_live(provider: dict, provider_raw: dict, fin: dict | None, vrep: dict | None, mom: dict) -> dict:
    """provider = Phase 2 screened fundamentals (anomalous values removed); provider_raw = full yfinance record."""
    fin = fin if (fin or {}).get("status") == "ok" else {}
    flow = {k: v["value"] for k, v in (fin.get("ttm") or {}).items()}
    fmeta = {k: {"end": v["end"], "filed": v.get("filed"), "basis": v.get("basis", "TTM"), "tag": v.get("tag")} for k, v in (fin.get("ttm") or {}).items()}
    inst = {k: v["value"] for k, v in (fin.get("instant") or {}).items()}
    imeta = {k: {"end": v["end"], "filed": v.get("filed"), "basis": v.get("basis", "latest balance sheet"), "tag": v.get("tag")} for k, v in (fin.get("instant") or {}).items()}
    hist = fin.get("history") or {}
    roe_rep = ((vrep or {}).get("reported") or {}).get("roe") or {}
    raw = (vrep or {}).get("raw") or {}
    mcap = _f(provider.get("marketCap")) or _f(raw.get("market_cap"))
    q_ccy = raw.get("currency") or provider_raw.get("currency")
    f_ccy = raw.get("financial_currency") or provider_raw.get("financialCurrency")
    from .fx import rate
    fx = rate(f_ccy, q_ccy) if q_ccy and f_ccy and q_ccy != f_ccy else None
    return {"mode": "live", "flow": flow, "fmeta": fmeta, "inst": inst, "imeta": imeta, "hist": hist, "asof": None,
            "equity_begin": _f(roe_rep.get("equity_begin")) or _prior_instant(hist, "equity", imeta.get("equity"), None), "assets_begin": _prior_instant(hist, "assets", imeta.get("assets"), None),
            "mcap": mcap, "mcap_source": "provider (Phase 2 checked)" if provider.get("marketCap") else "verification raw",
            "price": _f(raw.get("price")) or _f(provider_raw.get("currentPrice")), "forward_eps": _f(raw.get("forward_eps")), "splits": [],
            "n_analysts": _f(provider_raw.get("numberOfAnalystOpinions")), "provider": provider, "provider_raw": provider_raw,
            "vrep": vrep or {}, "mom": mom, "currencies": {"quote": q_ccy, "reporting": f_ccy, "fx": fx}}


def inputs_pit(hist: dict, asof: str, price: float | None, mom: dict, splits: list | None = None) -> dict:
    """Historical inputs: only SEC values filed before `asof`; fiscal-year flows; provider data unavailable.
    `price` must be the split-adjusted (not dividend-adjusted) close on `asof`."""
    snap = fin_mod.as_of(hist, asof)
    flow = {k: v["value"] for k, v in snap.items() if hist[k]["kind"] == "flow"}
    inst = {k: v["value"] for k, v in snap.items() if hist[k]["kind"] == "instant"}
    meta = {k: {"end": v["end"], "filed": v["filed"], "basis": v["basis"], "tag": v.get("tag")} for k, v in snap.items()}
    mc = fin_mod.market_cap_as_of(price, hist, asof, splits)
    return {"mode": "pit", "flow": flow, "fmeta": meta, "inst": inst, "imeta": meta, "hist": hist, "asof": asof,
            "equity_begin": _prior_instant(hist, "equity", meta.get("equity"), asof),
            "assets_begin": _prior_instant(hist, "assets", meta.get("assets"), asof),
            "mcap": mc["value"] if mc else None, "mcap_flags": (mc or {}).get("flags", []),
            "mcap_source": "split-adjusted close x shares outstanding filed before the date" if mc else "unavailable (no point-in-time shares)",
            "price": price, "forward_eps": None, "n_analysts": None, "provider": {}, "provider_raw": {}, "vrep": {}, "mom": mom,
            "splits": splits or []}


def _prior_instant(hist, item, meta, asof):
    """Instant value about one year before the latest one (for averages)."""
    v = (hist or {}).get(item)
    if not v or not meta:
        return None
    from datetime import date
    end = date.fromisoformat(meta["end"])
    best = None
    for e, vers in v["obs"].items():
        if abs((end - date.fromisoformat(e)).days - 365) <= 10:
            k = fin_mod.known(vers, asof) if asof else max(vers, key=lambda x: x[0])
            if k:
                best = k[1]
    return best


# ------------------------------------------------------------------ computation
def total_debt(inst: dict, imeta: dict) -> dict | None:
    """Total financial debt without double counting. Order of preference:
      1. a genuinely combined long- plus short-term debt tag (DebtLongtermAndShorttermCombinedAmount), used alone;
         components, when also tagged, only cross-check it;
      2. non-current debt + current maturities + short-term borrowings, whichever are tagged. DebtCurrent already
         includes short-term debt, so short-term borrowings are not added to it;
      3. LongTermDebt only when no non-current tag exists. Filers differ on whether LongTermDebt includes current
         maturities, so it is never assumed: with a separate current-maturities tag the total is ambiguous and left
         missing; without one it is used as reported and flagged partial.
    Operating-lease liabilities are always excluded; finance leases are included only when the debt tag embeds them
    (LongTermDebtAndCapitalLeaseObligations...). Returns value, tags used, method, coverage and flags."""
    tag = lambda k: (imeta.get(k) or {}).get("tag")  # noqa: E731
    comb, lt = inst.get("debt_combined"), inst.get("debt_long_term")
    nc, cur, st = inst.get("debt_noncurrent"), inst.get("debt_current"), inst.get("short_borrowings")
    cur_has_st = tag("debt_current") == "DebtCurrent"
    lease = any("CapitalLease" in (tag(k) or "") for k in ("debt_noncurrent", "debt_current"))
    lease_note = "; finance leases included via tag" if lease else ""
    if comb is not None:
        rec = {"value": comb, "tags": [tag("debt_combined")], "method": "combined long- and short-term debt tag", "coverage": "complete", "flags": []}
        if nc is not None:
            parts = nc + (cur or 0.0) + (0.0 if cur_has_st else (st or 0.0))
            if comb and abs(parts - comb) / abs(comb) > 0.05:
                rec["flags"].append(f"tagged components sum to {parts:,.0f}, combined tag {comb:,.0f}: combined tag used")
        return rec
    if nc is not None:
        used = ["debt_noncurrent"] + (["debt_current"] if cur is not None else []) + (["short_borrowings"] if (st is not None and not cur_has_st) else [])
        val = sum(inst[k] for k in used)
        missing = ([] if cur is not None else ["current maturities"]) + ([] if (st is not None or cur_has_st) else ["short-term borrowings"])
        flags = []
        if st is not None and cur_has_st:
            flags.append("short-term borrowings not added: DebtCurrent already includes short-term debt")
        if lt is not None and cur is not None and lt and abs(lt - (nc + cur)) / abs(lt) > 0.05 and abs(lt - nc) / abs(lt) > 0.05:
            flags.append(f"LongTermDebt {lt:,.0f} matches neither non-current nor non-current + current: check tags")
        return {"value": val, "tags": [tag(k) for k in used], "method": "sum of " + ", ".join(k.replace("_", " ") for k in used) + lease_note,
                "coverage": "complete" if not missing else "partial (" + " and ".join(missing) + " not tagged; may be zero)", "flags": flags}
    if lt is not None:
        if cur is not None:
            return {"value": None, "tags": [tag("debt_long_term"), tag("debt_current")], "method": "LongTermDebt and a current-maturities tag without a non-current tag",
                    "coverage": "ambiguous (cannot tell whether LongTermDebt already includes current maturities): debt left missing", "flags": []}
        val = lt + (st or 0.0)
        return {"value": val, "tags": [tag("debt_long_term")] + ([tag("short_borrowings")] if st is not None else []),
                "method": "LongTermDebt as reported" + (" + short-term borrowings" if st is not None else ""),
                "coverage": "partial (current maturities not separately tagged; LongTermDebt may or may not include them)", "flags": []}
    if cur is not None or st is not None:
        used = (["debt_current"] if cur is not None else []) + (["short_borrowings"] if (st is not None and not cur_has_st) else [])
        return {"value": sum(inst[k] for k in used), "tags": [tag(k) for k in used], "method": "current debt only",
                "coverage": "partial (no long-term debt tag)", "flags": []}
    return None


def _total_debt(I) -> tuple[float | None, str | None]:
    d = total_debt(I["inst"], I["imeta"])
    if not d or d["value"] is None:
        return None, (d or {}).get("coverage")
    flags = ("; " + "; ".join(d["flags"])) if d.get("flags") else ""
    return d["value"], f"{d['method']} [{', '.join(t for t in d['tags'] if t)}]; coverage {d['coverage']}; operating leases excluded{flags}"


def _growth(series: list, min_base=0.0):
    if len(series) < 2:
        return None
    (e1, v1), (e0, v0) = series[-1], series[-2]
    return v1 / v0 - 1 if v0 and v0 > min_base else None


def compute(I: dict) -> dict:
    """{metric: {value, status, source, basis, period_end, filed, note}} for every catalogue metric that can be
    computed; anything else is absent (missing). Plausibility screening is applied here."""
    fl, ins, P = I["flow"], I["inst"], I["provider"]
    pit = I["mode"] == "pit"
    out = {}

    def put(k, v, status, source, item=None, note=None, meta=None):
        v = _f(v) if not (isinstance(v, float) and math.isinf(v)) else v
        if v is None:
            return
        m = meta or (I["fmeta"].get(item) if item in I["fmeta"] else I["imeta"].get(item)) or {}
        lo, hi = CATALOG[k]["plausible"]
        if not math.isinf(v) and not (lo <= v <= hi):
            status, note = "anomalous", f"outside plausible range [{lo}, {hi}]" + (f"; {note}" if note else "")
        out[k] = {"value": v, "status": status, "source": source, "basis": m.get("basis"), "period_end": m.get("end"),
                  "filed": m.get("filed"), "note": note}

    def provider(k, key, status_key=None, transform=lambda x: x, note=None):
        if pit:
            out.setdefault(k, {"value": None, "status": "not_point_in_time", "source": "provider", "note": "no dated source for this provider field"})
            return
        if k in out or P.get(key) is None:
            return
        st = (((I["vrep"].get("reported") or {}).get(status_key) or {}).get("status")) if status_key else None
        put(k, transform(P[key]), st if st in ("verified", "unverified") else "unverified", "provider", note=note,
            meta={"basis": "provider (latest)"})

    rev, ni, oi = fl.get("revenue"), fl.get("net_income"), fl.get("operating_income")
    eq, mcap = ins.get("equity"), I["mcap"]
    debt, debt_note = _total_debt(I)
    cash = ins.get("cash")
    ebitda = oi + fl["da"] if (oi is not None and fl.get("da") is not None) else None
    fcf = fl["ocf"] - fl["capex"] if (fl.get("ocf") is not None and fl.get("capex") is not None) else None
    ev = mcap + debt - (cash or 0.0) if (mcap and debt is not None) else None   # no debt tag -> EV unknown (not debt-free)
    rep = "reported"

    # ---- quality
    if ni is not None and eq is not None and I["equity_begin"] is not None:
        if eq > 0 and I["equity_begin"] > 0:
            st = (((I["vrep"].get("reported") or {}).get("roe") or {}).get("status"))
            put("roe", ni / ((eq + I["equity_begin"]) / 2), "verified" if st == "verified" else rep, "sec", "net_income")
        else:
            out["roe"] = {"value": None, "status": "missing", "source": "sec", "note": "non-positive equity: ROE not meaningful"}
    if "roe" not in out:
        provider("roe", "returnOnEquity", "roe")
    tang = eq - (ins.get("goodwill") or 0.0) - (ins.get("intangibles") or 0.0) if eq is not None else None
    if ni is not None and tang is not None:
        if tang > 0:
            put("rotce", ni / tang, rep, "sec", "net_income", None if ins.get("goodwill") is not None else "no goodwill tag: tangible = total equity")
        else:
            out["rotce"] = {"value": None, "status": "missing", "source": "sec", "note": "non-positive tangible equity"}
    if oi is not None and eq is not None and debt is not None:
        ic = eq + debt - (cash or 0.0)
        if ic > 0:
            put("roic", oi * (1 - TAX) / ic, rep, "sec", "operating_income", "invested capital = equity + debt - cash")
    if rev and rev > 0:
        if fl.get("gross_profit") is not None:
            put("gross_margin", fl["gross_profit"] / rev, rep, "sec", "gross_profit")
        if oi is not None:
            st = (((I["vrep"].get("reported") or {}).get("op_margin") or {}).get("status"))
            put("op_margin", oi / rev, "verified" if st == "verified" else rep, "sec", "operating_income")
        if fcf is not None:
            put("fcf_margin", fcf / rev, rep, "sec", "ocf")
        if ebitda is not None:
            put("ebitda_margin", ebitda / rev, rep, "sec", "operating_income")
        if fl.get("sbc") is not None:
            put("sbc_to_revenue", fl["sbc"] / rev, rep, "sec", "sbc")
        if fl.get("rnd") is not None:
            put("rnd_intensity", fl["rnd"] / rev, rep, "sec", "rnd")
        if fl.get("capex") is not None:
            put("capex_intensity", fl["capex"] / rev, rep, "sec", "capex")
        if ins.get("rpo") is not None:
            put("rpo_coverage", ins["rpo"] / rev, rep, "sec", "rpo")
    provider("gross_margin", "grossMargins")
    provider("op_margin", "operatingMargins", "op_margin")
    if "fcf_margin" not in out and not pit and P.get("freeCashflow") is not None and _f(P.get("totalRevenue")):
        put("fcf_margin", P["freeCashflow"] / P["totalRevenue"], "unverified", "provider", meta={"basis": "provider (latest)"})
    asof = I["asof"]
    sh = fin_mod.annual_values(I["hist"], "shares_diluted", asof)
    if len(sh) >= 2:
        g = _growth(sh)
        if g is not None:
            put("dilution", g, rep, "sec", meta={"basis": "fiscal year", "end": sh[-1][0]})
    nis = fin_mod.annual_values(I["hist"], "net_income", asof)[-6:]
    if len(nis) >= 4:
        v = np.array([x[1] for x in nis])
        m = np.mean(np.abs(v))
        if m > 0:
            put("earnings_variability", float(np.std(v, ddof=1) / m), rep, "sec", meta={"basis": f"{len(v)} fiscal years", "end": nis[-1][0]})

    # ---- growth (fiscal years from dated history, identical live and historical)
    revs = fin_mod.annual_values(I["hist"], "revenue", asof)
    g = _growth(revs)
    if g is not None:
        put("rev_growth", g, rep, "sec", meta={"basis": "fiscal year", "end": revs[-1][0]})
    else:
        provider("rev_growth", "revenueGrowth", note="provider: latest quarter vs year earlier")
    eps = fin_mod.annual_values(I["hist"], "eps_diluted", asof)
    if len(eps) >= 2:
        if eps[-2][1] > 0:
            put("eps_growth", eps[-1][1] / eps[-2][1] - 1, rep, "sec", meta={"basis": "fiscal year", "end": eps[-1][0]})
        else:
            out["eps_growth"] = {"value": None, "status": "missing", "source": "sec", "note": "prior-year EPS not positive: growth undefined"}
    if "eps_growth" not in out:
        provider("eps_growth", "earningsGrowth", note="provider: latest quarter vs year earlier")
    prem = fin_mod.annual_values(I["hist"], "premiums", asof)
    if _growth(prem) is not None:
        put("premium_growth", _growth(prem), rep, "sec", meta={"basis": "fiscal year", "end": prem[-1][0]})
    ffo_series = _ffo_series(I["hist"], asof)
    if _growth(ffo_series) is not None:
        put("ffo_growth", _growth(ffo_series), "approximate", "sec", meta={"basis": "fiscal year", "end": ffo_series[-1][0]})

    # ---- valuation (yields)
    if mcap and mcap > 0:
        if ni is not None:
            put("earnings_yield", ni / mcap, rep, "sec", "net_income", f"market cap: {I['mcap_source']}")
        if fcf is not None:
            put("fcf_yield", fcf / mcap, rep, "sec", "ocf")
        elif not pit and P.get("freeCashflow") is not None:
            cc = I.get("currencies") or {}
            if cc.get("quote") and cc.get("reporting") and cc["quote"] != cc["reporting"]:
                if cc.get("fx"):
                    put("fcf_yield", P["freeCashflow"] * cc["fx"]["rate"] / mcap, "unverified", "provider",
                        meta={"basis": f"provider (latest); free cash flow converted {cc['reporting']}->{cc['quote']} at {cc['fx']['rate']:.6g} ({cc['fx']['date']})"})
                else:
                    out["fcf_yield"] = {"value": None, "status": "missing", "source": "provider",
                                        "note": f"free cash flow in {cc['reporting']}, market value in {cc['quote']}: no stored FX rate, so not computed in mixed units"}
            else:
                put("fcf_yield", P["freeCashflow"] / mcap, "unverified", "provider", meta={"basis": "provider (latest)"})
        if len(nis) >= 3:
            put("normalized_earnings_yield", float(np.mean([x[1] for x in nis[-5:]])) / mcap, rep, "sec",
                meta={"basis": f"average of {min(5, len(nis))} fiscal years", "end": nis[-1][0]})
        if eq is not None:
            put("book_yield", eq / mcap, rep, "sec", "equity")
        if tang is not None:
            put("tangible_book_yield", tang / mcap, rep, "sec", "equity")
        ffo = _ffo_now(fl)
        if ffo is not None:
            put("ffo_yield", ffo[0] / mcap, "approximate", "sec", "net_income", ffo[1])
    if ev and ev > 0:
        if ebitda is not None:
            put("ebitda_ev", ebitda / ev, rep, "sec", "operating_income", debt_note)
        if rev is not None:
            put("ev_sales_yield", rev / ev, rep, "sec", "revenue", debt_note)
    if not pit and I["forward_eps"] is not None and I["price"] and (I["n_analysts"] or 0) >= _min_analysts():
        put("fwd_earnings_yield", I["forward_eps"] / I["price"], "estimate", "estimate", meta={"basis": "consensus forward EPS"})
    elif pit:
        out["fwd_earnings_yield"] = {"value": None, "status": "not_point_in_time", "source": "estimate", "note": "consensus history not archived"}

    # ---- balance sheet / financial risk
    if debt is not None and ebitda is not None:
        nd = debt - (cash or 0.0)
        if ebitda > 0:
            put("net_debt_ebitda", nd / ebitda, rep, "sec", "operating_income", debt_note)
        elif nd > 0:
            put("net_debt_ebitda", math.inf, rep, "sec", "operating_income", "net debt with non-positive EBITDA: ranked worst")
    elif not pit and _f(P.get("ebitda")) and _f(P.get("totalDebt")) is not None:
        e = _f(P["ebitda"])
        nd = _f(P["totalDebt"]) - (_f(P.get("totalCash")) or 0.0)
        put("net_debt_ebitda", nd / e if e > 0 else (math.inf if nd > 0 else None), "unverified", "provider", meta={"basis": "provider (latest)"})
    if oi is not None and fl.get("interest_expense"):
        if fl["interest_expense"] > 0:
            put("interest_coverage", oi / fl["interest_expense"], rep, "sec", "interest_expense")
    if eq is not None and ins.get("assets"):
        put("equity_to_assets", eq / ins["assets"], rep, "sec", "equity")
    if ins.get("cet1_ratio") is not None:
        put("capital_ratio", ins["cet1_ratio"], rep, "sec", "cet1_ratio", "CET1")
    elif ins.get("tier1_ratio") is not None:
        put("capital_ratio", ins["tier1_ratio"], rep, "sec", "tier1_ratio", "Tier 1 ratio (CET1 not tagged)")
    if cash is not None and fcf is not None:
        put("cash_runway", SELF_FUNDING_YEARS if fcf >= 0 else min(SELF_FUNDING_YEARS, cash / -fcf), rep, "sec", "cash",
            "free cash flow positive: self-funding (capped at 10 years)" if fcf >= 0 else None)

    # ---- industry operating
    if fl.get("nii") is not None and ins.get("assets"):
        base = (ins["assets"] + I["assets_begin"]) / 2 if I["assets_begin"] else ins["assets"]
        put("nii_to_assets", fl["nii"] / base, rep, "sec", "nii", None if I["assets_begin"] else "end-of-period assets")
    if fl.get("provision") is not None and ins.get("loans"):
        put("cost_of_risk", fl["provision"] / ins["loans"], rep, "sec", "provision")
    if fl.get("noninterest_expense") is not None and fl.get("nii") is not None and fl.get("noninterest_income") is not None:
        d = fl["nii"] + fl["noninterest_income"]
        if d > 0:
            put("efficiency_ratio", fl["noninterest_expense"] / d, rep, "sec", "noninterest_expense")
    if fl.get("claims") is not None and fl.get("premiums"):
        put("loss_ratio", fl["claims"] / fl["premiums"], rep, "sec", "claims")
    inv = _instant_series(I["hist"], "inventory", asof)
    if len(inv) >= 2 and len(revs) >= 2 and inv[-2][1] > 0 and _growth(revs) is not None:
        put("inventory_trend", (inv[-1][1] / inv[-2][1] - 1) - _growth(revs), rep, "sec", meta={"basis": "fiscal year", "end": inv[-1][0]})

    # ---- momentum (prices; production definitions)
    for k in ("mom_12_1", "mom_6m"):
        if I["mom"].get(k) is not None:
            put(k, I["mom"][k], "reported", "prices", meta={"basis": "price history"})
    return out


def _min_analysts():
    from . import config
    return config.VERIFICATION["min_analysts"]


def _ffo_now(fl):
    if fl.get("net_income") is None or fl.get("da") is None:
        return None
    g = fl.get("gain_on_property_sales")
    note = "approximate FFO = net income + D&A - gains on property sales" if g is not None else \
        "approximate FFO = net income + D&A (no gains-on-sale tag: may include gains)"
    return fl["net_income"] + fl["da"] - (g or 0.0), note


def _ffo_series(hist, asof):
    ni = dict(fin_mod.annual_values(hist, "net_income", asof))
    da = dict(fin_mod.annual_values(hist, "da", asof))
    gn = dict(fin_mod.annual_values(hist, "gain_on_property_sales", asof))
    return [(e, ni[e] + da[e] - gn.get(e, 0.0)) for e in sorted(set(ni) & set(da))]


def _instant_series(hist, item, asof):
    """Instants at fiscal-year ends (matched to annual revenue ends) known by asof."""
    v = (hist or {}).get(item)
    r = (hist or {}).get("revenue")
    if not v or not r:
        return []
    ends = set(r["obs"])
    out = []
    for e, vers in sorted(v["obs"].items()):
        if e in ends:
            k = fin_mod.known(vers, asof) if asof else max(vers, key=lambda x: x[0])
            if k:
                out.append((e, k[1]))
    return out


def markdown() -> str:
    """STOCK_METRICS.md: the metric catalogue and archetype weights (regenerate: python -m compass.metrics)."""
    from . import config
    L = ["# Stock-v2 metric catalogue", "", f"Generated from `compass/metrics.py` and `compass/config.py` (model {config.STOCK_V2['version']}). "
         "Direction +1 = higher is better, -1 = lower is better, 0 = informational. Anchors: value scored 0 -> value scored 100 "
         "on the absolute scale. Scope: broadest peer level at which the metric is still compared.", "",
         "| Metric | Factor | Dir. | Unit | Definition | Source | Limitations | Anchors | Scope |", "|---|---|---|---|---|---|---|---|---|"]
    for k, c in CATALOG.items():
        a = "–" if not c["anchors"] else f"{c['anchors'][0]} -> {c['anchors'][1]}"
        L.append(f"| `{k}` {c['label']} | {c['factor'] or 'info'} | {c['direction']:+d} | {c['unit']} | {c['definition']} | {c['source']} | {c['limitations']} | {a} | {c['scope']} |")
    L += ["", "## Archetype weights", "", "| Archetype | Quality | Growth | Momentum | Valuation | Balance sheet | Operating | Metrics | Rationale |", "|---|---|---|---|---|---|---|---|---|"]
    for k, v in config.ARCHETYPES.items():
        w = v["weights"]
        L.append(f"| {v['label']} | " + " | ".join(f"{w[f]:.0%}" for f in config.STOCK_V2["factors"]) + f" | {', '.join(v['metrics'])} | {v['why']} |")
    L += ["", "## Requested but not available (not proxied)", ""] + [f"- **{k}**: {'; '.join(v)}" for k, v in UNAVAILABLE.items()]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    print(markdown(), end="")


# ------------------------------------------------------------------ experimental factors (research only)
def _months_back(d: str, n: int) -> str:
    """Same day n months earlier, clamped to the month's length (2016-03-31 minus 1 month -> 2016-02-29)."""
    import calendar
    y, m = int(d[:4]), int(d[5:7]) - n
    while m <= 0:
        y, m = y - 1, m + 12
    if len(d) < 10:
        return f"{y:04d}-{m:02d}"
    day = min(int(d[8:10]), calendar.monthrange(y, m)[1])
    return f"{y:04d}-{m:02d}-{day:02d}"


def experimental(I: dict, archetype: str, today: str | None = None) -> dict:
    """The four candidate factors, each only where economically applicable; {id: {value, status, note, ...}}."""
    from datetime import date
    asof = I["asof"] or today or date.today().isoformat()
    hist = I["hist"]
    out = {}

    def na(k):
        if archetype in NOT_APPLICABLE[k]:
            out[k] = {"value": None, "status": "not_applicable", "note": CATALOG[k]["limitations"]}
            return True
        return False
    revs = fin_mod.annual_values(hist, "gross_profit", I["asof"])
    assets = _instant_series_any(hist, "assets", I["asof"])
    if not na("gross_profitability") and revs and len(assets) >= 2:
        a = dict(assets)
        e = revs[-1][0]
        prev = [x for x in a if abs(_days(e, x) - 365) <= 10]
        if e in a and prev:
            out["gross_profitability"] = {"value": revs[-1][1] / ((a[e] + a[prev[-1]]) / 2), "status": "reported", "period_end": e}
    ni, ocf = dict(fin_mod.annual_values(hist, "net_income", I["asof"])), dict(fin_mod.annual_values(hist, "ocf", I["asof"]))
    if not na("accruals") and len(assets) >= 2:
        a = dict(assets)
        common = sorted(set(ni) & set(ocf) & set(a))
        if common:
            e = common[-1]
            prev = [x for x in a if abs(_days(e, x) - 365) <= 10]
            if prev:
                out["accruals"] = {"value": (ni[e] - ocf[e]) / ((a[e] + a[prev[-1]]) / 2), "status": "reported", "period_end": e}
    if not na("asset_growth") and len(assets) >= 2:
        a = dict(assets)
        e = assets[-1][0]
        prev = [x for x in a if abs(_days(e, x) - 365) <= 10]
        if prev and a[prev[-1]] > 0:
            rec = {"value": a[e] / a[prev[-1]] - 1, "status": "reported", "period_end": e}
            gw = dict(_instant_series_any(hist, "goodwill", I["asof"]))
            if e in gw and prev[-1] in gw and (gw[e] - gw[prev[-1]]) > 0.10 * a[prev[-1]]:
                rec["note"] = f"acquisition-driven: goodwill rose by {(gw[e] - gw[prev[-1]]) / a[prev[-1]]:.0%} of prior assets"
                rec["acquisition_flag"] = True
            out["asset_growth"] = rec
    from . import config
    win = config.STOCK_V2["issuance"]
    now = fin_mod.shares_as_of(hist, asof, I.get("splits"))
    for k, n in (("net_issuance_12m", 12), ("net_issuance_36m", 36)):
        rec = issuance(hist, asof, n, I.get("splits"), now, win)
        if rec:
            out[k] = rec
    for k, v in out.items():
        if v.get("value") is not None:
            lo, hi = CATALOG[k]["plausible"]
            if not (lo <= v["value"] <= hi):
                v["status"], v["note"] = "anomalous", f"outside plausible range [{lo}, {hi}]"
    return out


def _months_between(a: str, b: str) -> float:
    return _days(a, b) / 30.4375


def issuance(hist: dict, asof: str, n: int, splits, now: dict | None, win: dict) -> dict | None:
    """Split-adjusted change in point-in-time shares outstanding over ~n months, measured between two dated counts:
      current    latest count filed before `asof`; its as-of date must be within max_current_age_months of `asof`
      historical latest count filed before (asof - n months); its as-of date must be within max_lookback_gap_months of
                 that lookback date, and the actual elapsed time must be within the same tolerance of n months.
    Outside these windows the metric is missing (status 'missing' with the reason), so a multi-year gap is never
    reported as 12-month issuance. Records actual elapsed months."""
    if not now:
        return None
    age = _months_between(asof, now["as_of"])
    if age > win["max_current_age_months"]:
        return {"value": None, "status": "missing", "note": f"latest share count is {age:.1f} months old at the scoring date "
                f"(max {win['max_current_age_months']})", "elapsed_months": None}
    target = _months_back(asof, n)
    then = fin_mod.shares_as_of(hist, target, splits)
    if not then or not then["value"] > 0:
        return {"value": None, "status": "missing", "note": f"no share count filed before {target}", "elapsed_months": None}
    gap = _months_between(target, then["as_of"])
    elapsed = _months_between(now["as_of"], then["as_of"])
    if gap > win["max_lookback_gap_months"] or abs(elapsed - n) > win["max_lookback_gap_months"]:
        return {"value": None, "status": "missing", "elapsed_months": round(elapsed, 1),
                "note": f"historical share count dated {then['as_of']} is {gap:.1f} months from the {n}-month lookback date "
                        f"(elapsed {elapsed:.1f} months; tolerance {win['max_lookback_gap_months']})"}
    return {"value": now["value"] / then["value"] - 1, "status": "reported", "period_end": now["as_of"], "start": then["as_of"],
            "elapsed_months": round(elapsed, 1), "note": "; ".join(now["flags"] + then["flags"]) or None}


def _days(a: str, b: str) -> int:
    from datetime import date
    return abs((date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days)


def _instant_series_any(hist, item, asof):
    """All period-end instants known by asof (oldest first)."""
    v = (hist or {}).get(item)
    if not v:
        return []
    out = []
    for e, vers in sorted(v["obs"].items()):
        k = fin_mod.known(vers, asof) if asof else max(vers, key=lambda x: x[0])
        if k:
            out.append((e, k[1]))
    return out
