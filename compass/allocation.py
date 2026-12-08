"""Live output of the stage-6 research model (paper mode): macro allocation separated from relative selection.

Macro decides HOW MUCH equity (exposure) and WHERE (sector budgets from the production phase and inflation tilts);
relative strength (momentum and trend, no macro input) decides WHICH industry ETFs fill each sector budget. Rules
are frozen in config.RESEARCH_MODEL and mirror separation.PRIMARY. The live US phase comes from the OECD CLI, whereas
the historical research used first-release industrial production as a proxy, so the live signal is related to the
tested one but not identical. Country views are shown as context only: no historical test supports them.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import config, scoring
from .recommend import conviction


def relative_scores(idf: pd.DataFrame) -> pd.Series:
    """Relative score 0-100 from momentum and trend only (cross-sectional z, same transforms as production)."""
    w = config.RESEARCH_MODEL["relative_weights"]
    mom = scoring._nanmean([scoring.z(idf.mom_12_1) * 0.6, scoring.z(idf.mom_6m) * 0.4], [0.6, 0.4])
    parts = {"momentum": mom, "trend": scoring.z(idf.trend)}
    s, _ = scoring.combine(parts, w)
    return s


def build(idf: pd.DataFrame, regime: dict, cdf: pd.DataFrame | None = None) -> dict:
    M = config.RESEARCH_MODEL
    phase, infl = regime.get("us_phase"), int(regime.get("us_infl_dir") or 0)
    risk_off = phase == "Contraction"
    expo = M["exposure"]["risk_off_equity"] if risk_off else 1.0
    tilts = scoring.sector_tilts(phase, infl) if phase else {c: 0.0 for c, _, _ in config.SECTORS}
    df = idf.copy()
    df["relative_score"] = relative_scores(df)
    df = df[df.relative_score.notna()]
    sectors = sorted(df.sector.unique())
    n = df.groupby("sector").size()
    mult = {s: max(0.0, 1 + M["tilt_scale"] * tilts.get(s, 0.0) / 2) for s in sectors}
    raw = {s: n[s] * mult[s] for s in sectors}
    tot = sum(raw.values()) or 1.0
    budgets = {s: raw[s] / tot for s in sectors}
    positions, sector_rows = [], []
    for s in sectors:
        g = df[df.sector == s].sort_values("relative_score", ascending=False)
        k = max(1, math.ceil(M["select_share"] * len(g)))
        pick = g.head(k)
        for etf, r in pick.iterrows():
            w = expo * budgets[s] / k
            sig = [r.mom_12_1 > 0 if pd.notna(r.mom_12_1) else None, r.mom_6m > 0 if pd.notna(r.mom_6m) else None,
                   r.trend > 0 if pd.notna(r.trend) else None]
            c, agree, lvl = conviction(float(r.relative_score), sig, float(r.get("coverage", 1.0) or 1.0))
            positions.append({"proxy": etf, "name": r["name"], "sector": s, "weight": w, "relative_score": float(r.relative_score),
                              "sector_rank": int(list(g.index).index(etf)) + 1, "sector_size": len(g), "conviction": c, "level": lvl,
                              "mom_12_1": _f(r.mom_12_1), "mom_6m": _f(r.mom_6m), "trend": _f(r.trend),
                              "why": f"Sector budget {budgets[s] * expo:.1%} ({'overweight' if mult[s] > 1 else 'underweight' if mult[s] < 1 else 'neutral'} "
                                     f"from {phase or 'unknown'} tilt {tilts.get(s, 0):+.1f}); ranked {list(g.index).index(etf) + 1} of {len(g)} "
                                     f"in sector on momentum and trend.",
                              "risks": _risks(r, mult[s])})
        sector_rows.append({"sector": s, "budget": budgets[s] * expo, "neutral_budget": n[s] / len(df) * expo, "tilt": tilts.get(s, 0.0),
                            "multiplier": mult[s], "industries": len(g), "selected": [e for e in pick.index]})
    cap = M["max_position"]
    for p in positions:
        p["weight"] = round(min(p["weight"], cap), 6)
    cash = round(1 - sum(p["weight"] for p in positions), 6)
    cyc = sum(r["budget"] for r in sector_rows if r["sector"] in ("DISC", "INDU", "MATL", "FINL", "TECH"))
    dfn = sum(r["budget"] for r in sector_rows if r["sector"] in ("STAP", "HLTH", "UTIL"))
    infl_sens = sum(r["budget"] for r in sector_rows if r["sector"] in ("ENRG", "MATL"))
    regional = None
    if cdf is not None and len(cdf):
        top = cdf.sort_values("score", ascending=False)
        row = lambda i, r: {"iso3": r.get("iso3", i), "name": r.get("name"), "score": _f(r.get("score")), "phase": r.get("phase")}  # noqa: E731
        regional = {"strongest": [row(i, r) for i, r in top.head(5).iterrows()],
                    "weakest": [row(i, r) for i, r in top.tail(5).iloc[::-1].iterrows()],
                    "note": "Country scores from the production model, shown as context. Not used for weights: no historical test of country allocation exists yet."}
    return {"model": {k: M[k] for k in ("id", "version", "frozen", "status")}, "rules": {k: M[k] for k in ("exposure", "tilt_scale", "select_share", "relative_weights")},
            "regime": {"us_phase": phase, "us_quadrant": regime.get("us_quadrant"), "us_infl_dir": infl},
            "risk_appetite": {"equity": expo, "cash": cash, "risk_off": risk_off,
                              "reason": "US phase is Contraction: equity halved under the frozen rule." if risk_off else
                                        f"US phase is {phase or 'unknown'}: full equity under the frozen rule (only Contraction reduces it)."},
            "tilts": {"cyclical": cyc, "defensive": dfn, "inflation_sensitive": infl_sens},
            "sectors": sorted(sector_rows, key=lambda r: -r["budget"]),
            "portfolio": {"positions": sorted(positions, key=lambda p: -p["weight"]), "cash": cash},
            "relative_ranking": [{"etf": e, "name": r["name"], "sector": r.sector, "relative_score": float(r.relative_score),
                                  "production_score": _f(r.score)} for e, r in df.sort_values("relative_score", ascending=False).iterrows()],
            "regional": regional,
            "caveats": ["Paper mode: the production model and weights are unchanged.",
                        "Live phase uses the OECD CLI; the research tested a first-release industrial-production proxy (US only).",
                        "Industry momentum was weak over 2016-2026 even though it was strong over 1926-2016."]}


def _risks(r, mult):
    out = []
    if pd.notna(r.trend) and r.trend < 0:
        out.append("price below its 200-day average")
    if pd.notna(r.mom_12_1) and r.mom_12_1 < 0:
        out.append("negative 12-1 month momentum (best of a weak sector)")
    if mult < 1:
        out.append("sector underweighted by the macro tilt")
    return out or ["momentum reversals after regime changes"]


def _f(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else float(x)
