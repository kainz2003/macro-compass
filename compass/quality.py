"""Company quality and competitive-advantage evidence from reported (SEC) financials.

Measurable evidence only. Every dimension lists the metrics behind it with their values and years; a dimension with no
usable data is reported as 'insufficient data', never scored. Qualitative factors that filings do not measure (brand
strength, switching costs, network effects, management quality, governance, competitive threats) are listed as
'not assessed: needs qualitative research' instead of being guessed.

Dimensions (each 0-1, from transparent piecewise-linear anchors; higher = stronger):
  returns on capital      ROE (5-year median) and the spread of ROIC over WACC (from the valuation model)
  competitive advantage   persistence: years with ROE > 12%, gross-margin level and stability (sd over 5 years)
  pricing power           gross-margin change through the 2021-2023 inflation (stable or rising = evidence of pricing power)
  earnings quality        free-cash-flow conversion (sum FCF / sum net income, up to 5 years) and SBC / revenue
  balance-sheet strength  net debt / EBITDA and interest cover (EBIT / interest)
  capital allocation      diluted share count change (3-year CAGR; buybacks positive, dilution negative) and ROIC vs WACC
  growth consistency      share of years with revenue growth and the 3-year revenue CAGR
Overall = mean of the scored dimensions; 'label' needs at least four scored dimensions.
"""
from __future__ import annotations

import statistics as st

from . import financials as fm
from . import metrics as mt

QUALITATIVE = ["brand strength", "switching costs", "network effects", "management quality", "governance", "competitive threats"]


def _anchor(x: float | None, pts: list[tuple[float, float]]) -> float | None:
    """piecewise-linear map from value to 0-1 score; pts sorted by value"""
    if x is None:
        return None
    if x <= pts[0][0]:
        return pts[0][1]
    for (a, sa), (b, sb) in zip(pts, pts[1:]):
        if x <= b:
            return sa + (sb - sa) * (x - a) / (b - a)
    return pts[-1][1]


def _ratio(hist: dict, num: str, den: str, k: int = 5) -> list[tuple[str, float]]:
    a, b = dict(fm.annual_values(hist, num)), dict(fm.annual_values(hist, den))
    return [(e, a[e] / b[e]) for e in sorted(set(a) & set(b)) if b[e]][-k:]


def _instant(hist: dict, item: str) -> dict[str, float]:
    v = (hist or {}).get(item) or {}
    out = {}
    for e, vers in (v.get("obs") or {}).items():
        if vers:
            out[e] = max(vers, key=lambda x: x[0])[1]
    return out


def assess(t: str, I: dict, valuation: dict | None = None) -> dict:
    hist, fl = I.get("hist") or {}, I.get("flow") or {}
    dims, ev = {}, {}

    def dim(name: str, parts: list[tuple[str, float | None, float | None, str]]):
        """parts: (metric, value, score, detail)"""
        ev[name] = [{"metric": m, "value": v, "score": None if s is None else round(s, 3), "detail": d} for m, v, s, d in parts]
        sc = [s for _, _, s, _ in parts if s is not None]
        dims[name] = round(sum(sc) / len(sc), 3) if sc else None

    eq = _instant(hist, "equity")
    ni = dict(fm.annual_values(hist, "net_income"))
    roes = [(e, ni[e] / eq[e]) for e in sorted(set(ni) & set(eq)) if eq[e] > 0][-5:]
    roe_med = st.median([x for _, x in roes]) if len(roes) >= 3 else None
    roic = ((valuation or {}).get("core") or {}).get("roic_base")
    wacc = next((a["value"] for a in (valuation or {}).get("assumptions", []) if a["name"] == "WACC"), None)
    spread = roic - wacc if roic is not None and wacc is not None else None
    dim("returns on capital", [("ROE, 5-year median", roe_med, _anchor(roe_med, [(0, 0), (0.08, 0.3), (0.15, 0.7), (0.25, 1)]), f"{len(roes)} fiscal years"),
                               ("ROIC - WACC", spread, _anchor(spread, [(-0.05, 0), (0, 0.4), (0.05, 0.75), (0.12, 1)]), "valuation model inputs")])
    gm = _ratio(hist, "gross_profit", "revenue")
    gm_lvl = st.median([x for _, x in gm]) if len(gm) >= 3 else None
    gm_sd = st.pstdev([x for _, x in gm]) if len(gm) >= 3 else None
    persist = sum(1 for _, x in roes if x > 0.12) / len(roes) if len(roes) >= 3 else None
    dim("competitive advantage (evidence)", [("share of years with ROE > 12%", persist, persist, f"{len(roes)} years"),
                                             ("gross margin, median", gm_lvl, _anchor(gm_lvl, [(0.1, 0), (0.3, 0.4), (0.5, 0.8), (0.7, 1)]), f"{len(gm)} years"),
                                             ("gross margin volatility (sd)", gm_sd, _anchor(-gm_sd if gm_sd is not None else None, [(-0.08, 0), (-0.03, 0.5), (-0.01, 1)]), "lower = more stable")])
    gmd = dict(gm)
    y21 = next((v for e, v in gmd.items() if e.startswith("2021")), None)
    y23 = next((v for e, v in gmd.items() if e.startswith("2023")), None)
    pp = y23 - y21 if y21 is not None and y23 is not None else None
    dim("pricing power (evidence)", [("gross margin change FY2021 -> FY2023", pp, _anchor(pp, [(-0.06, 0), (-0.02, 0.4), (0, 0.7), (0.02, 1)]), "inflation period; stable or rising margin suggests pricing power")])
    o, c = dict(fm.annual_values(hist, "ocf")), dict(fm.annual_values(hist, "capex"))
    yrs = sorted(set(o) & set(c) & set(ni))[-5:]
    fcf_conv = sum(o[e] - c[e] for e in yrs) / sum(ni[e] for e in yrs) if len(yrs) >= 3 and sum(ni[e] for e in yrs) > 0 else None
    sbc = fl.get("sbc") / fl["revenue"] if fl.get("sbc") is not None and fl.get("revenue") else None
    dim("earnings quality / cash conversion", [("FCF / net income (sum, up to 5 years)", fcf_conv, _anchor(fcf_conv, [(0.3, 0), (0.7, 0.5), (0.9, 0.8), (1.1, 1)]), f"{len(yrs)} years"),
                                               ("stock-based compensation / revenue", sbc, _anchor(-sbc if sbc is not None else None, [(-0.15, 0), (-0.05, 0.5), (-0.01, 1)]), "TTM")])
    inst = I.get("inst") or {}
    d = mt.total_debt(inst, I.get("imeta") or {})
    debt = d["value"] if d else None
    ebitda = fl["operating_income"] + fl["da"] if fl.get("operating_income") is not None and fl.get("da") is not None else None
    nd_e = (debt - (inst.get("cash") or 0)) / ebitda if debt is not None and ebitda and ebitda > 0 else None
    cover = fl["operating_income"] / fl["interest_expense"] if fl.get("operating_income") is not None and fl.get("interest_expense") else None
    dim("balance-sheet strength", [("net debt / EBITDA", nd_e, _anchor(-nd_e if nd_e is not None else None, [(-5, 0), (-3, 0.4), (-1, 0.8), (0, 1)]), "TTM; negative = net cash"),
                                   ("interest cover (EBIT / interest)", cover, _anchor(cover, [(1, 0), (3, 0.4), (8, 0.8), (15, 1)]), "TTM")])
    sh = fm.annual_values(hist, "shares_diluted")
    dil = (sh[-1][1] / sh[-4][1]) ** (1 / 3) - 1 if len(sh) >= 4 and sh[-4][1] > 0 else None
    dim("capital allocation", [("diluted shares, 3-year CAGR", dil, _anchor(-dil if dil is not None else None, [(-0.05, 0), (-0.01, 0.5), (0.01, 0.8), (0.03, 1)]), "negative = buybacks"),
                               ("ROIC - WACC", spread, _anchor(spread, [(-0.05, 0), (0, 0.4), (0.05, 0.75), (0.12, 1)]), "value created on invested capital")])
    rv = fm.annual_values(hist, "revenue")
    gr = [(b[1] / a[1] - 1) for a, b in zip(rv, rv[1:]) if a[1] > 0][-5:]
    share_up = sum(1 for x in gr if x > 0) / len(gr) if len(gr) >= 3 else None
    cagr = (rv[-1][1] / rv[-4][1]) ** (1 / 3) - 1 if len(rv) >= 4 and rv[-4][1] > 0 else None
    dim("growth consistency", [("share of years with revenue growth", share_up, share_up, f"{len(gr)} years"),
                               ("revenue 3-year CAGR", cagr, _anchor(cagr, [(-0.05, 0), (0.02, 0.4), (0.08, 0.8), (0.15, 1)]), "")])
    scored = [v for v in dims.values() if v is not None]
    overall = round(sum(scored) / len(scored), 3) if scored else None
    label = None if len(scored) < 4 else ("high" if overall >= 0.7 else "moderate" if overall >= 0.45 else "low")
    return {"ticker": t, "overall": overall, "label": label, "scored_dimensions": len(scored), "dimensions": dims, "evidence": ev,
            "not_assessed": {q: "needs qualitative research (not measurable from filings)" for q in QUALITATIVE},
            "kind": "model assessment from SEC-reported financials (facts in 'evidence'; scores are model judgements)",
            "method": __doc__.split("Dimensions")[1].strip()[:900]}
