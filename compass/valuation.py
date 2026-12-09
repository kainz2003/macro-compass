"""Phase 6B: automated company valuation (research; never feeds recommendations).

Answers: what is the business worth, on which assumptions, and how far is the price from that value?

METHOD SELECTION (industry, lifecycle and measured characteristics; reasons are reported)
  bank / insurer             residual income: justified P/B = (sustainable ROE - g) / (CoE - g) on (tangible) book
  REIT                       FFO capitalisation (approximate FFO; AFFO and NAV are not available) - lower confidence
  mining / energy producer   normalised free cash flow (average of up to 5 fiscal years) capitalised at the cost of equity;
                             cross-check: mid-cycle EBITDA x peer EV/EBITDA
  cyclical lifecycle         FCFF DCF on NORMALISED operating margin (median of up to 5 fiscal years), never peak margins
  early-stage / unprofitable revenue x peer EV/revenue (no DCF: cash flows cannot be forecast reliably)
  conglomerate               SOTP needs segment data, which is not available: FCFF DCF with that limitation stated
  otherwise                  FCFF DCF (two-stage: growth fades linearly to terminal growth over 10 years)
  cross-checks               peer-median P/E, EV/EBITDA, FCF yield, P/(T)B, P/FFO applied to the company's own figures

DCF (USD, nominal; filers' statements are USD for this universe)
  FCFF_t = EBIT_t (1 - tax) + D&A_t - capex_t - dNWC_t; D&A, capex and NWC as % of revenue (base-year ratios)
  terminal value = NOPAT_{N+1} (1 - g / RONIC) / (WACC - g), RONIC = max(WACC, min(base ROIC, WACC + 10pp)) so value
  never falls when terminal growth rises (growth is never value-destroying beyond the horizon)
  WACC: CoE = rf + beta x ERP (beta clipped 0.6-2.0, provider beta labelled unverified), Kd = interest / debt clipped
  to [rf + 0.5pp, rf + 6pp], market-value weights. Terminal growth <= rf.
EQUITY BRIDGE  EV - debt (no double counting, metrics.total_debt) + cash - minority interests = equity; operating
  leases are not subtracted because FCFF is after lease expense; / diluted shares (max of shares outstanding and
  diluted weighted-average shares).
Every assumption is labelled 'sourced' (filings, market data) or 'modelled'. Where inputs are inadequate the report
says a reliable valuation cannot be produced. No probabilities are attached to scenarios (Phase 6C is not built).
"""
from __future__ import annotations

import math

import numpy as np

from . import config
from . import financials as fm
from . import metrics as mt

ERP = 0.05                 # equity risk premium (modelled)
DEFAULT_RF = 0.0425        # used only when no 10y Treasury yield is available (modelled, flagged)
TERMINAL_G = 0.025
YEARS = 10
MAX_G0, MIN_G0 = 0.30, -0.10
DEFAULT_BETA = {"bank": 1.1, "insurer": 0.9, "utility": 0.7, "staples": 0.8, "reit": 0.9, "semiconductors": 1.3, "mining": 1.2,
                "energy_upstream": 1.2, "biotech": 1.3, "software": 1.15}


# ------------------------------------------------------------------ core formulas (mirrored in docs/js/analysis.js)
def dcf_fcff(p: dict) -> dict:
    """p: revenue0, g0, g_terminal, margin, tax, da_pct, capex_pct, nwc_pct, wacc, ronic, years. Returns rows, EV."""
    n, rev, rows, pv = int(p.get("years", YEARS)), p["revenue0"], [], 0.0
    for t in range(1, n + 1):
        g = p["g0"] + (p["g_terminal"] - p["g0"]) * (t - 1) / max(1, n - 1)
        new = rev * (1 + g)
        ebit = new * p["margin"]
        fcff = ebit * (1 - p["tax"]) + new * p["da_pct"] - new * p["capex_pct"] - (new - rev) * p["nwc_pct"]
        df = (1 + p["wacc"]) ** -t
        pv += fcff * df
        rows.append({"year": t, "growth": g, "revenue": new, "ebit": ebit, "nopat": ebit * (1 - p["tax"]), "da": new * p["da_pct"],
                     "capex": new * p["capex_pct"], "d_nwc": (new - rev) * p["nwc_pct"], "fcff": fcff, "discount": df, "pv": fcff * df})
        rev = new
    nopat_next = rev * (1 + p["g_terminal"]) * p["margin"] * (1 - p["tax"])
    tv = nopat_next * (1 - p["g_terminal"] / p["ronic"]) / (p["wacc"] - p["g_terminal"])
    pv_tv = tv * (1 + p["wacc"]) ** -n
    return {"rows": rows, "pv_explicit": pv, "terminal_value": tv, "pv_terminal": pv_tv, "ev": pv + pv_tv,
            "terminal_share": pv_tv / (pv + pv_tv) if (pv + pv_tv) else None}


def justified_pb(roe: float, coe: float, g: float) -> float:
    """Residual-income (Gordon) justified price-to-book."""
    return (roe - g) / (coe - g)


def capitalise(cf: float, r: float, g: float) -> float:
    return cf * (1 + g) / (r - g)


def bridge(ev: float, debt: float | None, cash: float | None, minority: float | None, shares: float) -> dict:
    eq = ev - (debt or 0.0) + (cash or 0.0) - (minority or 0.0)
    return {"enterprise_value": ev, "less_debt": debt, "plus_cash": cash, "less_minority_interests": minority,
            "leases": "operating leases not subtracted: FCFF is after lease expense", "equity_value": eq, "diluted_shares": shares,
            "value_per_share": eq / shares if shares else None}


def value_per_share(q: dict) -> float | None:
    """Per-share value from a report's inputs_js (Python twin of analysis.js valuePerShare)."""
    if q["kind"] == "ri":
        return q["book"] * (q["roe"] - q["g"]) / (q["coe"] - q["g"]) / q["shares"] if q["coe"] > q["g"] else None
    if q["kind"] == "cap":
        return capitalise(q["cf"], q["coe"], q["g"]) / q["shares"] if q["coe"] > q["g"] else None
    if q["wacc"] <= q["g_terminal"]:
        return None
    rb = q.get("roic_base")
    r = dict(q, ronic=q["wacc"] if rb is None else max(q["wacc"], min(rb, q["wacc"] + 0.10)))
    return bridge(dcf_fcff(r)["ev"], q["debt"], q["cash"], q["minority"], q["shares"])["value_per_share"]


# ------------------------------------------------------------------ helpers
def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) or math.isinf(v) else v


def _median(series, k=5):
    v = [x for _, x in series[-k:] if x is not None]
    return float(np.median(v)) if len(v) >= 3 else None


def _ratio_hist(hist, num, den, k=5):
    a, b = dict(fm.annual_values(hist, num)), dict(fm.annual_values(hist, den))
    return [(e, a[e] / b[e]) for e in sorted(set(a) & set(b)) if b[e]][-k:]


def peer_multiples(v2: dict) -> dict:
    """Peer medians (archetype, >= min_peers) of the inverse yields: P/E, EV/EBITDA, P/FCF, P/B, P/TB, P/FFO, EV/revenue."""
    keys = {"pe": "earnings_yield", "ev_ebitda": "ebitda_ev", "p_fcf": "fcf_yield", "pb": "book_yield", "ptb": "tangible_book_yield",
            "p_ffo": "ffo_yield", "ev_rev": "ev_sales_yield"}
    vals = {}
    for t, r in v2.items():
        m = {x["id"]: x for x in r["metrics"]}
        for k, mid in keys.items():
            x = m.get(mid) or {}
            if x.get("status") in ("reported", "verified", "approximate") and _f(x.get("value")) and x["value"] > 0:
                vals.setdefault(r["archetype"], {}).setdefault(k, []).append(1 / x["value"])
    return {a: {k: float(np.median(v)) for k, v in d.items() if len(v) >= config.STOCK_V2["min_peers"]} for a, d in vals.items()}


def select_method(arch: str, lifecycle: str, industry: str | None, I: dict) -> tuple[str, str]:
    fl = I["flow"]
    om = (fl.get("operating_income") / fl["revenue"]) if fl.get("revenue") and fl.get("operating_income") is not None else None
    fcf = fl["ocf"] - fl["capex"] if fl.get("ocf") is not None and fl.get("capex") is not None else None
    if arch in ("bank", "insurer"):
        return "residual_income", f"{arch}: value comes from earning a return on equity above its cost; cash-flow DCF is not meaningful for a balance-sheet business"
    if arch == "reit":
        return "ffo_capitalisation", "REIT: recurring cash earnings (FFO) drive value; AFFO and NAV are not available, so approximate FFO is capitalised"
    if arch in ("mining", "energy_upstream"):
        return "normalised_fcf", "commodity producer: current cash flow reflects the commodity cycle, so free cash flow is normalised over several years"
    if lifecycle == "Early-stage / high-growth" or (om is not None and om < 0.03) or (fcf is not None and fcf < 0 and arch != "financial_services"):
        return "revenue_multiple", "early-stage or currently unprofitable: cash flows cannot be forecast reliably, so a peer revenue multiple is used"
    if industry == "Conglomerates":
        return "dcf_fcff", "conglomerate: SOTP needs segment data (not available); consolidated FCFF DCF used with that limitation"
    if lifecycle == "Cyclical":
        return "dcf_fcff_normalised", "cyclical: DCF on normalised (multi-year median) operating margin, not current or peak margins"
    return "dcf_fcff", "established and profitable: free cash flow to the firm can be forecast from current economics"


# ------------------------------------------------------------------ company valuation
def value_company(t: str, I: dict, rec: dict, price: float | None, market: dict, peers: dict, industry: str | None = None) -> dict:
    arch, life = rec["archetype"], rec["lifecycle"]["label"]
    fl, ins, hist = I["flow"], I["inst"], I["hist"]
    A = []                                                   # assumptions: (name, value, kind, source)

    def assume(name, value, kind, source):
        unit = "x" if ("beta" in name or "EV/" in name) else ("money" if abs(value) > 1000 else "ratio")
        A.append({"name": name, "value": value, "kind": kind, "source": source, "unit": unit})
        return value
    out = {"ticker": t, "valuation_date": market.get("date"), "price": price, "currency": "USD", "archetype": arch, "lifecycle": life}
    sh_out = (ins.get("shares_outstanding") or None)
    sh_dil = fl.get("shares_diluted")
    shares = max(x for x in (sh_out, sh_dil) if x) if (sh_out or sh_dil) else None
    method, why = select_method(arch, life, industry, I)
    out.update(method=method, method_reason=why)
    missing = [k for k, v in (("price", price), ("diluted shares", shares)) if not v]
    if missing:
        return out | {"status": "not_valued", "reason": "reliable valuation cannot be produced: missing " + ", ".join(missing)}
    rf = assume("risk-free rate (10y Treasury)", market.get("rf") or DEFAULT_RF, "sourced" if market.get("rf") else "modelled", "FRED DGS10" if market.get("rf") else "default (no 10y yield available)")
    beta_p = _f(market.get("beta"))
    beta = assume("beta", float(np.clip(beta_p, 0.6, 2.0)) if beta_p else DEFAULT_BETA.get(arch, 1.0), "sourced (unverified provider)" if beta_p else "modelled",
                  "Yahoo beta, clipped 0.6-2.0" if beta_p else f"archetype default for {arch}")
    erp = assume("equity risk premium", ERP, "modelled", "long-run US estimate")
    coe = rf + beta * erp
    assume("cost of equity", coe, "modelled", "rf + beta x ERP")
    g = assume("terminal growth (nominal USD)", min(TERMINAL_G, rf), "modelled", "long-run nominal growth, capped at the risk-free rate")
    d = mt.total_debt(ins, I["imeta"])
    debt = d["value"] if d else None
    if d and d["value"] is None:
        return out | {"status": "not_valued", "reason": "reliable valuation cannot be produced: total debt is ambiguous (" + d["coverage"] + ")"}
    cash, minority = ins.get("cash"), ins.get("minority_interest")
    mcap = price * shares
    report = {"status": "valued"}
    if method == "residual_income":
        bv = ins.get("equity")
        tang = bv - (ins.get("goodwill") or 0) - (ins.get("intangibles") or 0) if bv is not None else None
        use_tb = arch == "bank" and tang is not None and tang > 0
        base_bv = tang if use_tb else bv
        ni = fl.get("net_income")
        if not base_bv or base_bv <= 0 or ni is None:
            return out | {"status": "not_valued", "reason": "reliable valuation cannot be produced: book value or earnings missing / not positive"}
        roe_now = ni / base_bv
        eqs = dict(mt._instant_series(hist, "equity", None))
        nis = dict(fm.annual_values(hist, "net_income"))
        roes = [(e, nis[e] / eqs[e]) for e in sorted(set(nis) & set(eqs)) if eqs[e] > 0][-5:]
        roe_med = _median(roes)
        roe = assume("sustainable ROE" + (" (on tangible book)" if use_tb else ""), float(np.clip(0.5 * roe_now + 0.5 * (roe_med if roe_med is not None else roe_now), 0.0, 0.30)),
                     "modelled", "50/50 current TTM and 5-year median ROE" if roe_med is not None else "current TTM ROE (no 5-year history)")
        assume("book value" + (" (tangible)" if use_tb else ""), base_bv, "sourced", "SEC balance sheet")

        def val(roe_, coe_, g_):
            return base_bv * justified_pb(roe_, coe_, g_) / shares if coe_ > g_ else None
        base = val(roe, coe, g)
        report.update(core={"book_value": base_bv, "justified_pb": justified_pb(roe, coe, g), "equity_value": base * shares if base else None},
                      bridge={"equity_value": base * shares if base else None, "diluted_shares": shares, "value_per_share": base,
                              "note": "residual income values equity directly; no enterprise bridge"})
        scen = {"bear": val(roe * 0.8, coe + 0.01, g), "base": base, "bull": val(min(0.35, roe * 1.15), coe - 0.005, g)}
        sens = {"rows": "sustainable ROE", "cols": "cost of equity", "row_values": [roe + x for x in (-0.04, -0.02, 0, 0.02, 0.04)],
                "col_values": [coe + x for x in (-0.01, -0.005, 0, 0.005, 0.01)]}
        sens["grid"] = [[val(r_, c_, g) for c_ in sens["col_values"]] for r_ in sens["row_values"]]
        report.update(scenarios=scen, sensitivity=[sens], inputs_js={"kind": "ri", "book": base_bv, "roe": roe, "coe": coe, "g": g, "shares": shares})
        drivers = ["sustainable ROE", "cost of equity"]
        excess = "excess capital versus regulatory targets is not modelled (CET1 targets not available)" if arch == "bank" else None
        if excess:
            report["limitations"] = [excess]
    elif method in ("ffo_capitalisation", "normalised_fcf"):
        if method == "ffo_capitalisation":
            gain = fl.get("gain_on_property_sales")
            cf = (fl["net_income"] + fl["da"] - (gain or 0)) if fl.get("net_income") is not None and fl.get("da") is not None else None
            label, src = "FFO (approximate, TTM)", "net income + D&A - gains on property sales" + ("" if gain is not None else " (no gains tag)")
            gg = assume("FFO growth to perpetuity", min(0.02, g), "modelled", "inflation-like long-run growth")
        else:
            o, c = dict(fm.annual_values(hist, "ocf")), dict(fm.annual_values(hist, "capex"))
            ser = [(e, o[e] - c[e]) for e in sorted(set(o) & set(c))][-5:]
            cf = float(np.mean([x for _, x in ser])) if len(ser) >= 3 else None
            label, src = f"normalised FCF (mean of {len(ser)} fiscal years)", "SEC operating cash flow - capex"
            gg = assume("normalised FCF growth", min(0.015, g), "modelled", "low growth for depleting / cyclical assets")
        if cf is None or cf <= 0:
            return out | {"status": "not_valued", "reason": f"reliable valuation cannot be produced: {label} unavailable or not positive"}
        assume(label, cf, "sourced", src)

        def val(cf_, r_, g_):
            return capitalise(cf_, r_, g_) / shares if r_ > g_ else None
        base = val(cf, coe, gg)
        report.update(core={"cash_flow": cf, "equity_value": base * shares}, bridge={"equity_value": base * shares, "diluted_shares": shares,
                      "value_per_share": base, "note": "equity cash flow capitalised at the cost of equity; no enterprise bridge"})
        scen = {"bear": val(cf * 0.8, coe + 0.01, gg), "base": base, "bull": val(cf * 1.15, coe - 0.005, gg)}
        sens = {"rows": label, "cols": "cost of equity", "row_values": [cf * x for x in (0.7, 0.85, 1.0, 1.15, 1.3)],
                "col_values": [coe + x for x in (-0.01, -0.005, 0, 0.005, 0.01)]}
        sens["grid"] = [[val(r_, c_, gg) for c_ in sens["col_values"]] for r_ in sens["row_values"]]
        report.update(scenarios=scen, sensitivity=[sens], inputs_js={"kind": "cap", "cf": cf, "coe": coe, "g": gg, "shares": shares})
        drivers = [label, "cost of equity"]
        report["limitations"] = (["AFFO (maintenance capex), NAV, occupancy and cap rates are not available: FFO overstates distributable cash"]
                                 if method == "ffo_capitalisation" else ["Commodity prices, production, costs and reserves are not modelled (not in filings data)"])
    elif method == "revenue_multiple":
        rev = fl.get("revenue")
        m = (peers.get(arch) or {}).get("ev_rev")
        if not rev or not m:
            return out | {"status": "not_valued", "reason": "reliable valuation cannot be produced: revenue or a peer EV/revenue median is missing"}
        assume("peer median EV/revenue", m, "sourced", f"{arch} peers (>= {config.STOCK_V2['min_peers']})")
        b = bridge(rev * m, debt, cash, minority, shares)
        base = b["value_per_share"]
        scen = {"bear": bridge(rev * m * 0.6, debt, cash, minority, shares)["value_per_share"], "base": base,
                "bull": bridge(rev * m * 1.4, debt, cash, minority, shares)["value_per_share"]}
        report.update(core={"revenue": rev, "ev_revenue": m}, bridge=b, scenarios=scen, sensitivity=[], inputs_js=None)
        drivers = ["peer EV/revenue multiple"]
        report["limitations"] = ["Relative valuation only: inherits any mispricing of the peer group; unit economics are not available"]
    else:
        rev, oi = fl.get("revenue"), fl.get("operating_income")
        if not rev or oi is None or debt is None:
            return out | {"status": "not_valued", "reason": "reliable valuation cannot be produced: revenue, operating income or debt missing"}
        revs = fm.annual_values(hist, "revenue")
        g_hist = (revs[-1][1] / revs[-4][1]) ** (1 / 3) - 1 if len(revs) >= 4 and revs[-4][1] > 0 else (revs[-1][1] / revs[-2][1] - 1 if len(revs) >= 2 and revs[-2][1] > 0 else None)
        g0 = assume("initial revenue growth", float(np.clip(0.5 * (g_hist if g_hist is not None else 0.04) + 0.5 * 0.05, MIN_G0, MAX_G0)), "modelled",
                    "50/50 three-year revenue CAGR and 5% (fades linearly to terminal growth)" if g_hist is not None else "5% default (no growth history)")
        om_hist = _median(_ratio_hist(hist, "operating_income", "revenue"))
        margin_now = oi / rev
        normal = method == "dcf_fcff_normalised" and om_hist is not None
        margin = assume("operating margin", om_hist if normal else margin_now, "sourced" if not normal else "modelled",
                        "median of up to 5 fiscal years (normalised)" if normal else "TTM operating margin")
        tax = assume("tax rate", mt.TAX, "modelled", "US statutory 21% (cash taxes not tagged consistently)")
        da_pct = assume("D&A / revenue", (fl.get("da") or 0) / rev if fl.get("da") is not None else 0.03, "sourced" if fl.get("da") is not None else "modelled", "TTM" if fl.get("da") is not None else "default 3%")
        capex_pct = assume("capex / revenue", (fl.get("capex") or 0) / rev if fl.get("capex") is not None else da_pct, "sourced" if fl.get("capex") is not None else "modelled",
                           "TTM" if fl.get("capex") is not None else "set equal to D&A")
        nwc = ((ins.get("receivables") or 0) + (ins.get("inventory") or 0) - (ins.get("payables") or 0)) / rev if (ins.get("receivables") is not None or ins.get("inventory") is not None) else 0.05
        nwc_pct = assume("net working capital / revenue", float(np.clip(nwc, -0.3, 0.6)), "sourced" if nwc != 0.05 else "modelled", "receivables + inventory - payables" if nwc != 0.05 else "default 5%")
        rint = fl.get("interest_expense")
        kd = assume("pre-tax cost of debt", float(np.clip(rint / debt, rf + 0.005, rf + 0.06)) if rint and debt else rf + 0.02, "sourced" if rint and debt else "modelled",
                    "interest expense / debt, bounded" if rint and debt else "rf + 2pp")
        wd = debt / (debt + mcap) if (debt + mcap) > 0 else 0
        wacc = assume("WACC", (1 - wd) * coe + wd * kd * (1 - tax), "modelled", f"market weights: debt {wd:.0%}")
        ic = (ins.get("equity") or 0) + debt - (cash or 0)
        roic = oi * (1 - tax) / ic if ic > 0 else None
        ronic = assume("return on new invested capital (terminal)", max(wacc, min(roic, wacc + 0.10)) if roic else wacc, "modelled",
                       "base ROIC bounded between WACC and WACC + 10pp")
        p = {"revenue0": rev, "g0": g0, "g_terminal": g, "margin": margin, "tax": tax, "da_pct": da_pct, "capex_pct": capex_pct,
             "nwc_pct": nwc_pct, "wacc": wacc, "ronic": ronic, "years": YEARS}
        if wacc <= g + 0.01:
            return out | {"status": "not_valued", "reason": "reliable valuation cannot be produced: WACC too close to terminal growth"}
        core = dcf_fcff(p)
        b = bridge(core["ev"], debt, cash, minority, shares)
        base = b["value_per_share"]

        def ps(**kw):
            q = dict(p, **kw)
            if q["wacc"] <= q["g_terminal"]:
                return None
            q["ronic"] = max(q["wacc"], min(roic, q["wacc"] + 0.10)) if roic else q["wacc"]
            return bridge(dcf_fcff(q)["ev"], debt, cash, minority, shares)["value_per_share"]
        scen = {"bear": ps(g0=g0 - 0.03, margin=margin * 0.8, wacc=wacc + 0.01), "base": base, "bull": ps(g0=g0 + 0.03, margin=margin * 1.15, wacc=wacc - 0.005)}
        s1 = {"rows": "WACC", "cols": "terminal growth", "row_values": [wacc + x for x in (-0.01, -0.005, 0, 0.005, 0.01)],
              "col_values": [min(g + x, rf) if x > 0 else g + x for x in (-0.01, -0.005, 0, 0.005)]}
        s1["grid"] = [[ps(wacc=w, g_terminal=gt) for gt in s1["col_values"]] for w in s1["row_values"]]
        s2 = {"rows": "initial revenue growth", "cols": "operating margin", "row_values": [g0 + x for x in (-0.04, -0.02, 0, 0.02, 0.04)],
              "col_values": [margin * x for x in (0.8, 0.9, 1.0, 1.1, 1.2)]}
        s2["grid"] = [[ps(g0=gr, margin=mg) for mg in s2["col_values"]] for gr in s2["row_values"]]
        s3 = {"rows": "capex / revenue", "cols": "WACC", "row_values": [capex_pct * x for x in (0.7, 0.85, 1.0, 1.15, 1.3)],
              "col_values": [wacc + x for x in (-0.01, 0, 0.01)]}
        s3["grid"] = [[ps(capex_pct=c_, wacc=w) for w in s3["col_values"]] for c_ in s3["row_values"]]
        report.update(core=core | {"params": p, "roic_base": roic}, bridge=b, scenarios=scen, sensitivity=[s1, s2, s3],
                      inputs_js={"kind": "dcf", **p, "roic_base": roic, "debt": debt, "cash": cash or 0, "minority": minority or 0, "shares": shares})
        drivers = ["WACC", "operating margin", "initial revenue growth", "terminal growth"]
        if core["terminal_share"] and core["terminal_share"] > 0.75:
            report.setdefault("limitations", []).append(f"terminal value is {core['terminal_share']:.0%} of enterprise value")
        if industry == "Conglomerates":
            report.setdefault("limitations", []).append("SOTP not possible without segment data")
    if report.get("scenarios", {}).get("base") is None or report["scenarios"]["base"] <= 0:
        return out | {"status": "not_valued", "reason": "reliable valuation cannot be produced: modelled equity value is not positive",
                      "assumptions": A}
    base = report["scenarios"]["base"]
    report["cross_checks"] = cross_checks(rec, I, peers.get(arch) or {}, debt, cash, minority, shares)
    out.update(report)
    out.update(assumptions=A, value_per_share=base, upside=base / price - 1, margin_of_safety=1 - price / base,
               drivers=drivers, confidence=confidence(rec, report, method, base))
    out["phase6c_inputs"] = {"scenario_values": report["scenarios"], "note": "scenario values only; no probabilities assigned"}
    return out


def cross_checks(rec, I, pm, debt, cash, minority, shares) -> list:
    fl, ins = I["flow"], I["inst"]
    out = []
    if pm.get("pe") and (fl.get("net_income") or 0) > 0:
        out.append({"method": "peer P/E", "multiple": pm["pe"], "value_per_share": fl["net_income"] * pm["pe"] / shares})
    if pm.get("ev_ebitda") and fl.get("operating_income") is not None and fl.get("da") is not None and debt is not None and (fl["operating_income"] + fl["da"]) > 0:
        out.append({"method": "peer EV/EBITDA", "multiple": pm["ev_ebitda"],
                    "value_per_share": bridge((fl["operating_income"] + fl["da"]) * pm["ev_ebitda"], debt, cash, minority, shares)["value_per_share"]})
    if pm.get("p_fcf") and fl.get("ocf") is not None and fl.get("capex") is not None and (fl["ocf"] - fl["capex"]) > 0:
        out.append({"method": "peer P/FCF", "multiple": pm["p_fcf"], "value_per_share": (fl["ocf"] - fl["capex"]) * pm["p_fcf"] / shares})
    if rec["archetype"] == "bank" and pm.get("ptb") and ins.get("equity"):
        tb = ins["equity"] - (ins.get("goodwill") or 0) - (ins.get("intangibles") or 0)
        if tb > 0:
            out.append({"method": "peer P/TBV", "multiple": pm["ptb"], "value_per_share": tb * pm["ptb"] / shares})
    elif rec["archetype"] == "insurer" and pm.get("pb") and ins.get("equity"):
        out.append({"method": "peer P/B", "multiple": pm["pb"], "value_per_share": ins["equity"] * pm["pb"] / shares})
    if rec["archetype"] == "reit" and pm.get("p_ffo") and fl.get("net_income") is not None and fl.get("da") is not None:
        out.append({"method": "peer P/FFO", "multiple": pm["p_ffo"], "value_per_share": (fl["net_income"] + fl["da"] - (fl.get("gain_on_property_sales") or 0)) * pm["p_ffo"] / shares})
    return out


def confidence(rec, report, method, base) -> dict:
    s = []
    comps = rec.get("confidence", {}).get("components", {})
    s.append(("data", float(np.mean([comps.get("factor_coverage", 0.5), comps.get("from_filings", 0.5)]))))
    ev = next((m.get("value") for m in rec["metrics"] if m["id"] == "earnings_variability" and m.get("value") is not None), None)
    s.append(("earnings stability", 1.0 if ev is None else float(np.clip(1 - ev, 0.2, 1.0))))
    s.append(("model suitability", {"dcf_fcff": 0.9, "dcf_fcff_normalised": 0.75, "residual_income": 0.8, "normalised_fcf": 0.6,
                                    "ffo_capitalisation": 0.5, "revenue_multiple": 0.4}[method]))
    s.append(("maturity", 0.5 if rec["lifecycle"]["label"].startswith("Early") else 0.8 if rec["lifecycle"]["label"] == "Cyclical" else 1.0))
    sc = report.get("scenarios", {})
    width = (sc.get("bull") - sc.get("bear")) / base if sc.get("bull") and sc.get("bear") else None
    s.append(("assumption sensitivity", 0.5 if width is None else float(np.clip(1.2 - width / 1.5, 0.2, 1.0))))
    xs = [c["value_per_share"] for c in report.get("cross_checks", []) if c.get("value_per_share") and c["value_per_share"] > 0]
    if xs:
        disp = abs(np.log(base / np.median(xs)))
        s.append(("cross-check agreement", float(np.clip(1 - disp, 0.2, 1.0))))
    c = float(np.mean([v for _, v in s]))
    return {"score": round(c, 3), "label": "high" if c >= 0.75 else "medium" if c >= 0.55 else "low",
            "components": {k: round(v, 3) for k, v in s}, "scenario_width": width}


def value_all(v2: dict, inputs: dict, prices: dict, market: dict, industries: dict, betas: dict) -> dict:
    peers = peer_multiples(v2)
    out = {}
    for t, rec in v2.items():
        if t not in inputs:
            continue
        try:
            out[t] = value_company(t, inputs[t], rec, prices.get(t), market | {"beta": betas.get(t)}, peers, industries.get(t))
        except Exception as e:  # noqa: BLE001 - one company's failure must not stop the others
            out[t] = {"ticker": t, "status": "error", "reason": f"valuation failed: {str(e)[:120]}"}
    return out
