"""Specialist frameworks for banks, insurers and REITs (SEC-reported data; proxies and gaps labelled).

BANKS     ROE, ROTCE (net income / tangible equity), NIM proxy (net interest income / average total assets: total
          assets, not earning assets, so it understates the true NIM), efficiency ratio, cost of risk (provision /
          loans), net charge-offs and non-performing loans / loans, loans / deposits, P/TBV and the justified P/TBV
          (ROTCE - g) / (CoE - g). CET1 only where the filer tags it in its 10-K XBRL (many do not; the complete
          source, FFIEC Y-9C, is not wired): otherwise unavailable.
INSURERS  loss ratio (claims / premiums), expense ratio ((policy acquisition + other underwriting expense) / premiums),
          combined ratio when both are tagged, investment yield (net investment income / investments), leverage
          (assets / equity) as a solvency PROXY (statutory RBC / Solvency II ratios and reserve adequacy are not in
          XBRL), ROE, P/B and justified P/B. Life insurers' combined ratios are not meaningful (flagged).
REITS     FFO = net income + D&A - gains on property sales (NAREIT approximation: total D&A, not real-estate D&A only),
          AFFO proxy = FFO - reported capex (conservative: capex includes development), P/FFO, NOI proxy = operating
          income + D&A, NAV at an ASSUMED capitalisation rate (6%, range 5-7%), net debt / EBITDA and the debt
          maturity ladder (next 12 months to after five years). Occupancy is not a standard XBRL tag: unavailable.
"""
from __future__ import annotations

CAP_RATE, CAP_RANGE = 0.06, (0.05, 0.07)
MATURITY_KEYS = ["debt_due_1y", "debt_due_2y", "debt_due_3y", "debt_due_4y", "debt_due_5y", "debt_due_after_5y"]


def _d(a, b):
    return a / b if a is not None and b not in (None, 0) else None


def _avg(hist_vals: list[float]) -> float | None:
    v = [x for x in hist_vals if x is not None]
    return sum(v) / len(v) if v else None


def analyse(arch: str, I: dict, price: float | None, coe: float | None = None, g: float = 0.025) -> dict | None:
    fl, ins = I.get("flow") or {}, I.get("inst") or {}
    shares = ins.get("shares_outstanding")
    mcap = price * shares if price and shares else None
    eq = ins.get("equity")
    roe = _d(fl.get("net_income"), eq)
    out = {"archetype": arch, "kind": "reported (SEC) ratios; proxies and unavailable items are labelled"}
    if arch == "bank":
        tang = eq - (ins.get("goodwill") or 0) - (ins.get("intangibles") or 0) if eq is not None else None
        rotce = _d(fl.get("net_income"), tang)
        prior_assets = I.get("prior_assets")
        nim = _d(fl.get("nii"), _avg([ins.get("assets"), prior_assets]))
        rev = (fl.get("nii") or 0) + (fl.get("noninterest_income") or 0)
        out.update(roe=roe, rotce=rotce, nim_proxy=nim, efficiency_ratio=_d(fl.get("noninterest_expense"), rev or None),
                   cost_of_risk=_d(fl.get("provision"), ins.get("loans")), nco_ratio=_d(fl.get("net_charge_offs"), ins.get("loans")),
                   npl_ratio=_d(ins.get("nonaccrual_loans"), ins.get("loans")), loans_to_deposits=_d(ins.get("loans"), ins.get("deposits")),
                   p_tbv=_d(mcap, tang),
                   cet1=({"value": ins["cet1_ratio"], "source": "SEC XBRL (filer-tagged)"} if ins.get("cet1_ratio") is not None
                         else {"available": False, "reason": "not tagged in this filer's SEC XBRL; the complete source is FFIEC Y-9C (not wired)"}),
                   notes={"nim_proxy": "denominator is average total assets (not earning assets): understates the true NIM"})
        if coe and rotce is not None and coe > g:
            out["justified_p_tbv"] = (rotce - g) / (coe - g)
    elif arch == "insurer":
        prem = fl.get("premiums")
        loss = _d(fl.get("claims"), prem)
        exp_num = (fl.get("acquisition_costs") or 0) + (fl.get("other_underwriting_expense") or 0)
        expr = _d(exp_num, prem) if exp_num else None
        out.update(roe=roe, loss_ratio=loss, expense_ratio=expr, combined_ratio=(loss + expr) if loss is not None and expr is not None else None,
                   investment_yield=_d(fl.get("investment_income"), ins.get("investments")), leverage_assets_to_equity=_d(ins.get("assets"), eq), p_b=_d(mcap, eq),
                   solvency={"available": False, "reason": "statutory RBC / Solvency II ratios and reserve adequacy are not in SEC XBRL; leverage is a proxy"},
                   notes={"combined_ratio": "property & casualty measure; not meaningful for life insurers"})
        if coe and roe is not None and coe > g:
            out["justified_p_b"] = (roe - g) / (coe - g)
    elif arch == "reit":
        ni, da = fl.get("net_income"), fl.get("da")
        ffo = ni + da - (fl.get("gain_on_property_sales") or 0) if ni is not None and da is not None else None
        affo = ffo - fl["capex"] if ffo is not None and fl.get("capex") is not None else None
        noi = fl["operating_income"] + da if fl.get("operating_income") is not None and da is not None else None
        debt = ins.get("debt_combined") or ins.get("debt_long_term") or 0
        nd = debt - (ins.get("cash") or 0)
        navs = {k: (noi / c - nd) / shares if noi and shares else None for k, c in (("base", CAP_RATE), ("low_cap_rate", CAP_RANGE[0]), ("high_cap_rate", CAP_RANGE[1]))}
        ladder = {k: ins.get(k) for k in MATURITY_KEYS if ins.get(k) is not None}
        out.update(ffo=ffo, affo_proxy=affo, p_ffo=_d(mcap, ffo), p_affo=_d(mcap, affo), noi_proxy=noi, net_debt_to_ebitda=_d(nd, noi),
                   nav_per_share={**navs, "assumption": f"cap rate {CAP_RATE:.0%} (range {CAP_RANGE[0]:.0%}-{CAP_RANGE[1]:.0%})"},
                   price_to_nav=_d(price, navs["base"]), debt_maturities=ladder or None,
                   debt_due_within_2y_share=_d((ladder.get("debt_due_1y") or 0) + (ladder.get("debt_due_2y") or 0), debt) if ladder else None,
                   occupancy={"available": False, "reason": "not a standard XBRL tag"},
                   notes={"ffo": "uses total D&A (NAREIT uses real-estate D&A)", "affo_proxy": "FFO minus all reported capex (includes development): conservative"})
    else:
        return None
    return out
